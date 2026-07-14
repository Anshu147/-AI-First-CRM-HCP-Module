import json
import re
import datetime
from typing import Dict, Any, List, Optional, Tuple
from sqlalchemy.orm import Session

from langchain_core.tools import tool
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, END

from backend.config import settings
from backend.database import SessionLocal
from backend.models import HCP, Interaction, ComplianceLog, FollowUp
from backend.schemas import ExtractedInteractionData

# -------------------------------------------------------------
# 1. DATABASE UTILITY FOR TOOLS
# -------------------------------------------------------------
def get_db_session() -> Session:
    return SessionLocal()

# -------------------------------------------------------------
# 2. DEFINITIONS OF THE 5 TOOLS
# -------------------------------------------------------------

@tool
def search_hcp_profile(query: str) -> str:
    """
    Searches the database for Healthcare Professionals (HCPs) by name, specialty, or institution.
    Use this to verify if the HCP exists and retrieve their current status and limits.
    """
    db = get_db_session()
    try:
        results = db.query(HCP).filter(
            (HCP.name.ilike(f"%{query}%")) |
            (HCP.specialty.ilike(f"%{query}%")) |
            (HCP.institution.ilike(f"%{query}%"))
        ).all()
        
        if not results:
            return f"No HCPs found matching '{query}'."
        
        hcp_list = []
        for h in results:
            hcp_list.append({
                "id": h.id,
                "name": h.name,
                "specialty": h.specialty,
                "institution": h.institution,
                "email": h.email,
                "phone": h.phone,
                "consent_status": h.consent_status,
                "max_samples_allowed": h.max_samples_allowed
            })
        return json.dumps(hcp_list)
    finally:
        db.close()

@tool
def compliance_consent_checker(hcp_id: int, topics: List[str], materials: List[Dict[str, Any]]) -> str:
    """
    Checks if a proposed interaction complies with pharmaceutical compliance rules.
    It verifies:
    1. HCP Consent Status (must be opted-in).
    2. Sample Distribution limits (total samples must not exceed max allowed).
    3. Discussion content (flags off-label topic discussions).
    """
    db = get_db_session()
    try:
        hcp = db.query(HCP).filter(HCP.id == hcp_id).first()
        if not hcp:
            return f"Error: HCP with ID {hcp_id} not found."
            
        logs = []
        is_compliant = True
        
        # Rule 1: Active Consent Check
        if not hcp.consent_status:
            is_compliant = False
            log_entry = ComplianceLog(
                hcp_id=hcp_id,
                rule_name="HCP Active Consent Check",
                status="FAILED",
                details="HCP has opted out or lacks active marketing consent. Interaction is restricted."
            )
            db.add(log_entry)
            logs.append({
                "rule_name": "HCP Active Consent Check",
                "status": "FAILED",
                "details": "HCP has opted out or lacks active marketing consent."
            })
        else:
            log_entry = ComplianceLog(
                hcp_id=hcp_id,
                rule_name="HCP Active Consent Check",
                status="PASSED",
                details="HCP has valid active consent."
            )
            db.add(log_entry)
            logs.append({
                "rule_name": "HCP Active Consent Check",
                "status": "PASSED",
                "details": "HCP has valid active consent."
            })

        # Rule 2: Sample Distribution Limits
        total_samples = 0
        for mat in materials:
            # Check if it looks like a sample pack
            name_lower = mat.get("name", "").lower()
            if "sample" in name_lower or "pack" in name_lower or "mg" in name_lower:
                total_samples += int(mat.get("quantity", 0))

        if total_samples > hcp.max_samples_allowed:
            is_compliant = False
            log_entry = ComplianceLog(
                hcp_id=hcp_id,
                rule_name="Sample Distribution Quantity Limit",
                status="FAILED",
                details=f"Distributed {total_samples} samples, exceeding the maximum allowed limit of {hcp.max_samples_allowed}."
            )
            db.add(log_entry)
            logs.append({
                "rule_name": "Sample Distribution Quantity Limit",
                "status": "FAILED",
                "details": f"Distributed {total_samples} samples, exceeding limit of {hcp.max_samples_allowed}."
            })
        elif total_samples > 0:
            log_entry = ComplianceLog(
                hcp_id=hcp_id,
                rule_name="Sample Distribution Quantity Limit",
                status="PASSED",
                details=f"Distributed {total_samples} samples, within safe limit of {hcp.max_samples_allowed}."
            )
            db.add(log_entry)
            logs.append({
                "rule_name": "Sample Distribution Quantity Limit",
                "status": "PASSED",
                "details": f"Distributed {total_samples} samples, within limit."
            })

        # Rule 3: Off-Label / Compliance Topic Flagging
        off_label_topics = ["off-label", "unapproved", "experimental usage", "new indication study"]
        flagged_topics = []
        for topic in topics:
            for ol in off_label_topics:
                if ol in topic.lower():
                    flagged_topics.append(topic)
                    
        if flagged_topics:
            log_entry = ComplianceLog(
                hcp_id=hcp_id,
                rule_name="Approved Indications Review",
                status="WARNING",
                details=f"Detected discussion of potential off-label uses: {', '.join(flagged_topics)}. Ensure medical affairs approval."
            )
            db.add(log_entry)
            logs.append({
                "rule_name": "Approved Indications Review",
                "status": "WARNING",
                "details": f"Discussion of off-label indication: {', '.join(flagged_topics)}."
            })
        else:
            log_entry = ComplianceLog(
                hcp_id=hcp_id,
                rule_name="Approved Indications Review",
                status="PASSED",
                details="Discussion topics were aligned with approved product indications."
            )
            db.add(log_entry)
            logs.append({
                "rule_name": "Approved Indications Review",
                "status": "PASSED",
                "details": "Discussion topics within approved indications."
            })
            
        db.commit()
        return json.dumps({
            "is_compliant": is_compliant,
            "logs": logs
        })
    except Exception as e:
        db.rollback()
        return f"Error in compliance check: {e}"
    finally:
        db.close()

@tool
def log_interaction(data_json: str) -> str:
    """
    Logs an interaction with an HCP in the database.
    Input should be a JSON string with keys:
    - hcp_id: int
    - interaction_type: str (e.g. In-person, Virtual, Email, Phone)
    - date_time: str (ISO format timestamp or YYYY-MM-DD HH:MM:SS)
    - attendees: List[str]
    - topics: List[str]
    - materials: List[Dict[str, Any]] (each with name and quantity)
    - sentiment: str (Positive, Neutral, Skeptical, Negative)
    - outcomes: str
    - follow_ups: str
    - summary: str
    """
    db = get_db_session()
    try:
        data = json.loads(data_json)
        hcp_id = data.get("hcp_id")
        
        hcp = db.query(HCP).filter(HCP.id == hcp_id).first()
        if not hcp:
            return f"Error: HCP with ID {hcp_id} not found."
            
        dt = datetime.datetime.utcnow()
        if data.get("date_time"):
            try:
                dt = datetime.datetime.fromisoformat(data["date_time"].replace("Z", "+00:00"))
            except:
                pass
                
        interaction = Interaction(
            hcp_id=hcp_id,
            interaction_type=data.get("interaction_type", "In-person"),
            date_time=dt,
            attendees=json.dumps(data.get("attendees", [])),
            topics=json.dumps(data.get("topics", [])),
            materials=json.dumps(data.get("materials", [])),
            sentiment=data.get("sentiment", "Neutral"),
            outcomes=data.get("outcomes", ""),
            follow_ups=data.get("follow_ups", ""),
            summary=data.get("summary", "")
        )
        
        db.add(interaction)
        db.commit()
        db.refresh(interaction)
        
        # Link compliance log entries to this interaction
        db.query(ComplianceLog).filter(
            ComplianceLog.hcp_id == hcp_id, 
            ComplianceLog.interaction_id == None
        ).update({ComplianceLog.interaction_id: interaction.id})
        db.commit()
        
        return json.dumps({
            "status": "SUCCESS",
            "message": "Interaction logged successfully.",
            "interaction_id": interaction.id,
            "hcp_name": hcp.name
        })
    except Exception as e:
        db.rollback()
        return f"Error logging interaction: {e}"
    finally:
        db.close()

@tool
def edit_interaction(interaction_id: int, updates_json: str) -> str:
    """
    Modifies an already logged interaction.
    Input should be the interaction ID and a JSON string containing the fields to update.
    """
    db = get_db_session()
    try:
        interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
        if not interaction:
            return f"Error: Interaction with ID {interaction_id} not found."
            
        updates = json.loads(updates_json)
        
        for k, v in updates.items():
            if k in ["attendees", "topics", "materials"] and isinstance(v, list):
                setattr(interaction, k, json.dumps(v))
            elif k == "date_time":
                try:
                    setattr(interaction, k, datetime.datetime.fromisoformat(v.replace("Z", "+00:00")))
                except:
                    pass
            elif hasattr(interaction, k):
                setattr(interaction, k, v)
                
        db.commit()
        db.refresh(interaction)
        
        return json.dumps({
            "status": "SUCCESS",
            "message": f"Interaction {interaction_id} updated successfully.",
            "interaction_id": interaction.id
        })
    except Exception as e:
        db.rollback()
        return f"Error updating interaction: {e}"
    finally:
        db.close()

@tool
def schedule_follow_up(interaction_id: int, action: str, due_date_str: str) -> str:
    """
    Schedules a follow-up action for a specific interaction.
    due_date_str must be in YYYY-MM-DD or ISO format.
    """
    db = get_db_session()
    try:
        interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
        if not interaction:
            return f"Error: Interaction with ID {interaction_id} not found."
            
        try:
            due_date = datetime.datetime.fromisoformat(due_date_str.replace("Z", "+00:00"))
        except:
            try:
                due_date = datetime.datetime.strptime(due_date_str, "%Y-%m-%d")
            except:
                due_date = datetime.datetime.utcnow() + datetime.timedelta(days=7)
                
        follow_up = FollowUp(
            interaction_id=interaction_id,
            hcp_id=interaction.hcp_id,
            action=action,
            due_date=due_date,
            status="PENDING"
        )
        db.add(follow_up)
        db.commit()
        db.refresh(follow_up)
        
        return json.dumps({
            "status": "SUCCESS",
            "message": "Follow-up scheduled successfully.",
            "follow_up_id": follow_up.id,
            "action": follow_up.action,
            "due_date": follow_up.due_date.isoformat()
        })
    except Exception as e:
        db.rollback()
        return f"Error scheduling follow-up: {e}"
    finally:
        db.close()


# List of tools for LangChain binding
tools = [search_hcp_profile, compliance_consent_checker, log_interaction, edit_interaction, schedule_follow_up]
tools_dict = {t.name: t for t in tools}

# -------------------------------------------------------------
# 3. ADVANCED LOCAL MOCK NLP EXTRACTOR (FALLBACK)
# -------------------------------------------------------------
def advanced_mock_extraction(text: str, current_form: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Uses rule-based heuristics and regex to parse HCP details, topics, samples, sentiment,
    outcomes, and follow-ups. Matches the behavior of a fine-tuned clinical/sales assistant.
    If current_form is provided, merges/updates the fields in-place.
    """
    # 1. Parse baseline state from current_form if provided
    baseline = {}
    updated_fields = []
    
    if current_form:
        # Resolve HCP name if hcp_id is present
        baseline_hcp_id = current_form.get("hcp_id")
        baseline_hcp_name = None
        if baseline_hcp_id:
            db = get_db_session()
            try:
                h_id = int(baseline_hcp_id)
                db_hcp = db.query(HCP).filter(HCP.id == h_id).first()
                if db_hcp:
                    baseline_hcp_name = db_hcp.name
            except Exception:
                pass
            finally:
                db.close()
        
        # Parse attendees
        attendees_val = current_form.get("attendees") or ""
        if isinstance(attendees_val, str):
            attendees_list = [a.strip() for a in attendees_val.split(",") if a.strip()]
        elif isinstance(attendees_val, list):
            attendees_list = attendees_val
        else:
            attendees_list = []

        # Parse topics
        topics_val = current_form.get("topics") or ""
        if isinstance(topics_val, str):
            topics_list = [t.strip() for t in topics_val.split(",") if t.strip()]
        elif isinstance(topics_val, list):
            topics_list = topics_val
        else:
            topics_list = []

        # Parse materials
        materials_val = current_form.get("materials")
        materials_list = []
        if isinstance(materials_val, str) and materials_val.strip():
            try:
                materials_list = json.loads(materials_val)
                if not isinstance(materials_list, list):
                    materials_list = []
            except Exception:
                pass
        elif isinstance(materials_val, list):
            materials_list = materials_val
            
        baseline = {
            "hcp_id": int(baseline_hcp_id) if baseline_hcp_id else None,
            "hcp_name": baseline_hcp_name,
            "interaction_type": current_form.get("interaction_type") or "In-person",
            "date_time": current_form.get("date_time") or datetime.datetime.utcnow().isoformat(),
            "attendees": attendees_list,
            "topics": topics_list,
            "materials": materials_list,
            "sentiment": current_form.get("sentiment") or "Neutral",
            "outcomes": current_form.get("outcomes") or "",
            "follow_ups": current_form.get("follow_ups") or "",
            "summary": current_form.get("summary") or ""
        }

    # 2. Extract HCP Name from text
    hcp_name = None
    # Prioritize matching seeded database names directly (since CRM has registry)
    db_names = ["Sarah Jenkins", "Robert Chen", "Lisa Cuddy"]
    for name in db_names:
        if name.lower() in text.lower():
            hcp_name = name
            break
            
    if not hcp_name:
        hcp_match = re.search(r'(?:dr\.|doctor)\s+([a-z]+(?:\s+[a-z]+){0,2})', text, re.IGNORECASE)
        if hcp_match:
            candidate = hcp_match.group(1).strip()
            # Clean up candidate by splitting at common transition/verb/stop words
            stop_pattern = r'\b(and|discussed|shared|met|to|for|with|who|was|has|had|did|gave|sent|today|yesterday|tomorrow|this|at|in|on|about|from|the|a|an)\b'
            candidate = re.split(stop_pattern, candidate, flags=re.IGNORECASE)[0].strip()
            hcp_name = candidate.title()
        else:
            # Fallback search for names
            name_list = ["Sarah Jenkins", "Robert Chen", "Sarah", "Robert", "Dr. Jenkins", "Dr. Chen"]
            for name in name_list:
                if name.lower() in text.lower():
                    hcp_name = name.replace("Dr. ", "").title()
                    break

    # 3. Extract Interaction Type
    interaction_type = None
    if any(k in text.lower() for k in ["call", "phone", "telephonic"]):
        interaction_type = "Phone"
    elif any(k in text.lower() for k in ["virtual", "zoom", "teams", "video", "online"]):
        interaction_type = "Virtual"
    elif any(k in text.lower() for k in ["email", "written"]):
        interaction_type = "Email"
    elif any(k in text.lower() for k in ["lunch", "dinner", "breakfast", "meal", "learn"]):
        interaction_type = "Lunch & Learn"
    elif any(k in text.lower() for k in ["in-person", "visit"]):
        interaction_type = "In-person"

    # 4. Attendees
    attendees = []
    # Match "with X" or "X joined"
    joined_match = re.findall(r'(?:with|joined by)\s+([a-z]+(?:\s+[a-z]+)?)(?:\s+and\s+([a-z]+(?:\s+[a-z]+)?))?', text, re.IGNORECASE)
    for m in joined_match:
        for val in m:
            if val and val.strip() and not any(k in val.lower() for k in ["dr", "doctor", "him", "her", "me", "the"]):
                attendees.append(val.strip().title())

    # 5. Topics
    topics = []
    topic_keywords = {
        "Cardioxa": ["cardioxa", "new drug", "cardio", "product x"],
        "Efficacy & Safety": ["efficacy", "effective", "safe", "safety", "side effect", "adverse", "efficiency"],
        "Clinical Trial Data": ["trial", "study", "clinical", "results", "phase"],
        "Formulary & Pricing": ["pricing", "cost", "formulary", "insurance", "co-pay", "coverage"]
    }
    for topic, keywords in topic_keywords.items():
        if any(kw in text.lower() for kw in keywords):
            topics.append(topic)

    # 6. Materials/Samples
    sample_qty_match = re.search(r'(?:sample quantity|samples|quantity|qty)\s+(?:to\s+)?(\d+)', text, re.IGNORECASE)
    if not sample_qty_match:
        sample_qty_match = re.search(r'(\d+)\s+(?:sample|pack|brochure|study|literature|paper)', text, re.IGNORECASE)
        
    sample_matches = re.findall(r'(\d+)\s+([a-z0-9\s\-]+)?(sample|pack|brochure|study|literature|paper)', text, re.IGNORECASE)

    # 7. Sentiment
    sentiment = None
    if any(k in text.lower() for k in ["positive", "happy", "excited", "liked", "impressed", "great"]):
        sentiment = "Positive"
    elif any(k in text.lower() for k in ["skeptical", "concerned", "worried", "hesitant", "doubt"]):
        sentiment = "Skeptical"
    elif any(k in text.lower() for k in ["negative", "disliked", "complained", "bad", "angry"]):
        sentiment = "Negative"
    elif "neutral" in text.lower():
        sentiment = "Neutral"

    # 8. Outcomes
    outcomes = None
    if "side effect" in text.lower() or "safety" in text.lower():
        outcomes = "HCP expressed safety concerns regarding potential side effects."
    elif "positive" in text.lower() or "excited" in text.lower():
        outcomes = "HCP expressed interest in prescribing Cardioxa to eligible patients."

    # 9. Follow-ups
    follow_ups = None
    if any(k in text.lower() for k in ["call", "phone"]):
        follow_ups = "Schedule follow-up phone call to address questions."
    elif any(k in text.lower() for k in ["email", "send"]):
        follow_ups = "Send clinical trial study papers via email."
    elif any(k in text.lower() for k in ["visit", "meeting", "follow-up"]):
        follow_ups = "Schedule follow-up meeting in next cycle."

    # Now merge or initialize final state
    if current_form:
        extracted = dict(baseline)
        
        # Smart merge checks - only apply updates if the user message contains keywords indicating the field is updated
        hcp_mentioned = any(kw in text.lower() for kw in ["hcp", "dr.", "dr ", "doctor", "physician", "sarah", "jenkins", "robert", "chen", "lisa", "cuddy"])
        int_mentioned = any(kw in text.lower() for kw in ["call", "phone", "telephonic", "virtual", "zoom", "teams", "video", "online", "email", "written", "lunch", "dinner", "breakfast", "meal", "learn", "in-person", "visit", "meeting"])
        sent_mentioned = any(kw in text.lower() for kw in ["positive", "happy", "excited", "liked", "impressed", "great", "skeptical", "concerned", "worried", "hesitant", "doubt", "negative", "disliked", "complained", "bad", "angry", "neutral", "sentiment"])
        mat_mentioned = any(kw in text.lower() for kw in ["sample", "pack", "brochure", "literature", "quantity", "qty", "material", "study", "paper"]) or any(c.isdigit() for c in text)
        topics_mentioned = any(kw in text.lower() for kw in ["topic", "discuss", "efficacy", "safety", "trial", "study", "pricing", "formulary", "cardioxa", "cost", "coverage"])
        attendees_mentioned = any(kw in text.lower() for kw in ["attendee", "joined", "with", "present", "alone"])
        followups_mentioned = any(kw in text.lower() for kw in ["follow", "schedule", "send", "email", "call", "next"])
        outcomes_mentioned = any(kw in text.lower() for kw in ["outcome", "result", "agree", "decide", "prescribe", "receptive", "skeptic"])

        # Merge HCP
        if hcp_mentioned and hcp_name and hcp_name != baseline.get("hcp_name"):
            extracted["hcp_name"] = hcp_name
            extracted["hcp_id"] = None  # Reset ID to trigger resolution from name
            updated_fields.append(f"HCP to Dr. {hcp_name}")
            
        # Merge Interaction Type
        if int_mentioned and interaction_type and interaction_type != baseline.get("interaction_type"):
            extracted["interaction_type"] = interaction_type
            updated_fields.append(f"Interaction Type to {interaction_type}")
            
        # Merge Attendees
        if attendees_mentioned and attendees:
            combined_attendees = list(set(baseline.get("attendees", []) + attendees))
            if len(combined_attendees) != len(baseline.get("attendees", [])):
                extracted["attendees"] = combined_attendees
                updated_fields.append("Attendees")
                
        # Merge Topics
        if topics_mentioned and topics:
            combined_topics = list(set(baseline.get("topics", []) + topics))
            if len(combined_topics) != len(baseline.get("topics", [])):
                extracted["topics"] = combined_topics
                updated_fields.append("Topics")
                
        # Merge Materials/Samples
        if mat_mentioned:
            if sample_qty_match:
                qty = int(sample_qty_match.group(1))
                has_updated_sample = False
                for mat in extracted["materials"]:
                    if "sample" in mat.get("name", "").lower() or "pack" in mat.get("name", "").lower():
                        if mat.get("quantity") != qty:
                            mat["quantity"] = qty
                            has_updated_sample = True
                            updated_fields.append(f"sample quantity to {qty}")
                            break
                if not has_updated_sample:
                    extracted["materials"].append({"name": "Cardioxa 10mg Sample Pack", "quantity": qty})
                    updated_fields.append(f"added {qty} Cardioxa 10mg Sample Pack")
            elif sample_matches:
                new_mats = []
                for qty_str, prefix, item_type in sample_matches:
                    qty = int(qty_str)
                    item_type = item_type.lower()
                    name = "Cardioxa 10mg Sample Pack" if ("sample" in item_type or "pack" in item_type) else ("Cardioxa Clinical Brochure" if "brochure" in item_type else f"Cardioxa {item_type.title()}")
                    new_mats.append({"name": name, "quantity": qty})
                if json.dumps(new_mats) != json.dumps(baseline.get("materials")):
                    extracted["materials"] = new_mats
                    updated_fields.append("Materials/Samples")
                    
        # Merge Sentiment
        if sent_mentioned and sentiment and sentiment != baseline.get("sentiment"):
            extracted["sentiment"] = sentiment
            updated_fields.append(f"Sentiment to {sentiment}")
            
        # Merge Outcomes
        if outcomes_mentioned and outcomes and outcomes != baseline.get("outcomes"):
            extracted["outcomes"] = outcomes
            updated_fields.append("Outcomes")
            
        # Merge Follow-ups
        if followups_mentioned and follow_ups and follow_ups != baseline.get("follow_ups"):
            extracted["follow_ups"] = follow_ups
            updated_fields.append("Follow-up action")
            
        if updated_fields:
            extracted["summary"] = f"Updated CRM Form Log. Changes: {', '.join(updated_fields)}."
    else:
        # Default fallback/from-scratch extraction
        extracted = {
            "hcp_name": hcp_name or "Sarah Jenkins",
            "interaction_type": interaction_type or "In-person",
            "date_time": datetime.datetime.utcnow().isoformat(),
            "attendees": attendees,
            "topics": topics if topics else ["Product Presentation"],
            "materials": [],
            "sentiment": sentiment or "Neutral",
            "outcomes": outcomes or "HCP was receptive to information.",
            "follow_ups": follow_ups or "No follow-up action specified.",
            "summary": ""
        }
        if sample_matches:
            for qty_str, prefix, item_type in sample_matches:
                qty = int(qty_str)
                item_type = item_type.lower()
                name = "Cardioxa 10mg Sample Pack" if ("sample" in item_type or "pack" in item_type) else ("Cardioxa Clinical Brochure" if "brochure" in item_type else f"Cardioxa {item_type.title()}")
                extracted["materials"].append({"name": name, "quantity": qty})
        if not extracted["materials"]:
            if "brochure" in text.lower():
                extracted["materials"].append({"name": "Cardioxa Clinical Brochure", "quantity": 1})
            elif "sample" in text.lower():
                extracted["materials"].append({"name": "Cardioxa 10mg Sample Pack", "quantity": 2})
                
        extracted["summary"] = f"Logged a {extracted['interaction_type'].lower()} interaction with Dr. {extracted['hcp_name']}. Topics discussed: {', '.join(extracted['topics'])}."

    # Run DB checks for mock validation
    db = get_db_session()
    compliance_checks = []
    try:
        # Match HCP
        name_q = extracted["hcp_name"]
        db_hcp = db.query(HCP).filter(HCP.name.ilike(f"%{name_q}%")).first()
        if not db_hcp:
            # Create a default HCP if none exists to ensure consistency
            db_hcp = HCP(
                name=name_q,
                specialty="Cardiology",
                institution="General Medical Center",
                email=f"{name_q.lower().replace(' ', '.')}@medical.org",
                phone="555-0199",
                consent_status=True,
                max_samples_allowed=5
            )
            db.add(db_hcp)
            db.commit()
            db.refresh(db_hcp)
            
        extracted["hcp_id"] = db_hcp.id
        extracted["hcp_name"] = db_hcp.name  # Canonical Name
        
        # Run compliance checks
        checker_res = compliance_consent_checker.invoke({
            "hcp_id": db_hcp.id,
            "topics": extracted["topics"],
            "materials": extracted["materials"]
        })
        checker_data = json.loads(checker_res)
        compliance_checks = checker_data.get("logs", [])
    finally:
        db.close()

    # Generate suggested follow-ups
    suggested_follow_ups = []
    due_delta_days = 7
    days_match = re.search(r'in\s+(\d+)\s+(day|week)', text, re.IGNORECASE)
    if days_match:
        val = int(days_match.group(1))
        unit = days_match.group(2).lower()
        due_delta_days = val * 7 if "week" in unit else val

    due_date = (datetime.datetime.utcnow() + datetime.timedelta(days=due_delta_days)).date().isoformat()

    if "phone" in extracted["follow_ups"].lower() or "call" in extracted["follow_ups"].lower():
        suggested_follow_ups.append({
            "action": "Schedule follow-up call to review clinical trial response",
            "due_date": due_date,
            "reason": "Verify if HCP reviewed the literature provided."
        })
    elif "email" in extracted["follow_ups"].lower() or "pdf" in extracted["follow_ups"].lower() or "send" in extracted["follow_ups"].lower():
        suggested_follow_ups.append({
            "action": "Email peer-reviewed Phase III study PDF",
            "due_date": due_date,
            "reason": "Address safety questions with published clinical trial data."
        })
    else:
        suggested_follow_ups.append({
            "action": "Follow-up office visit",
            "due_date": due_date,
            "reason": "Assess patient feedback on samples distributed."
        })

    return extracted, compliance_checks, suggested_follow_ups

# -------------------------------------------------------------
# 4. LANGGRAPH AGENT WORKFLOW DEFINITION
# -------------------------------------------------------------

class State:
    def __init__(self):
        self.messages = []
        self.extracted_data = {}
        self.compliance_checks = []
        self.suggested_follow_ups = []
        self.reply = ""

def normalize_form_state(form: Dict[str, Any]) -> Dict[str, Any]:
    normalized = dict(form)
    
    # 1. Normalize attendees
    attendees_val = form.get("attendees")
    if isinstance(attendees_val, str):
        if attendees_val.strip() and attendees_val.strip().lower() != "none":
            normalized["attendees"] = [a.strip() for a in attendees_val.split(",") if a.strip()]
        else:
            normalized["attendees"] = []
    elif not isinstance(attendees_val, list):
        normalized["attendees"] = []
        
    # 2. Normalize topics
    topics_val = form.get("topics")
    if isinstance(topics_val, str):
        if topics_val.strip():
            normalized["topics"] = [t.strip() for t in topics_val.split(",") if t.strip()]
        else:
            normalized["topics"] = []
    elif not isinstance(topics_val, list):
        normalized["topics"] = []
        
    # 3. Normalize materials
    materials_val = form.get("materials")
    if isinstance(materials_val, str):
        if materials_val.strip():
            try:
                m_list = json.loads(materials_val)
                if isinstance(m_list, list):
                    normalized["materials"] = m_list
                else:
                    normalized["materials"] = []
            except Exception:
                normalized["materials"] = []
        else:
            normalized["materials"] = []
    elif not isinstance(materials_val, list):
        normalized["materials"] = []
        
    return normalized

def run_agent_workflow(user_message: str, session_id: str = "default", current_form: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Main entrypoint that runs the LangGraph state machine.
    If GROQ_API_KEY is available, we run a stateful LangGraph agent.
    If not, we run the advanced local mock NLP extractor.
    Both paths execute the exact same database tools to guarantee state mutation.
    """
    if current_form:
        current_form = normalize_form_state(current_form)

    # Check if Groq key exists and is valid
    use_mock = True
    if settings.GROQ_API_KEY and len(settings.GROQ_API_KEY) > 10:
        use_mock = False
        
    if use_mock:
        # --- PATH A: ADVANCED LOCAL NLP EXTRACTOR ---
        extracted, compliance, follow_ups = advanced_mock_extraction(user_message, current_form)
        
        materials_str = ', '.join([f"{m['quantity']}x {m['name']}" for m in extracted['materials']]) or 'None'
        # Formulate reply
        if current_form:
            updated_fields = []
            
            # Compare HCP Name
            baseline_hcp_id = current_form.get("hcp_id")
            baseline_hcp_name = None
            if baseline_hcp_id:
                db = get_db_session()
                try:
                    h_id = int(baseline_hcp_id)
                    db_hcp = db.query(HCP).filter(HCP.id == h_id).first()
                    if db_hcp:
                        baseline_hcp_name = db_hcp.name
                except:
                    pass
                finally:
                    db.close()
            
            if extracted.get("hcp_name") != baseline_hcp_name:
                updated_fields.append(f"HCP to Dr. {extracted['hcp_name']}")
                
            # Compare Interaction Type
            if extracted.get("interaction_type") != current_form.get("interaction_type"):
                updated_fields.append(f"Interaction Type to {extracted['interaction_type']}")
                
            # Compare Sentiment
            if extracted.get("sentiment") != current_form.get("sentiment"):
                updated_fields.append(f"Sentiment to {extracted['sentiment']}")
                
            # Compare Materials
            baseline_mats = []
            m_val = current_form.get("materials")
            if isinstance(m_val, str) and m_val.strip():
                try:
                    baseline_mats = json.loads(m_val)
                except:
                    pass
            elif isinstance(m_val, list):
                baseline_mats = m_val
                
            if json.dumps(extracted.get("materials")) != json.dumps(baseline_mats):
                qty_val = None
                for mat in extracted.get("materials", []):
                    for b_mat in baseline_mats:
                        if mat.get("name") == b_mat.get("name") and mat.get("quantity") != b_mat.get("quantity"):
                            qty_val = mat.get("quantity")
                if qty_val is not None:
                    updated_fields.append(f"sample quantity to {qty_val}")
                else:
                    updated_fields.append("Materials/Samples")

            # Compare Follow-up
            if extracted.get("follow_ups") != current_form.get("follow_ups"):
                updated_fields.append("Follow-up action")

            if updated_fields:
                reply = f"I have corrected the following fields in the form: {', '.join(updated_fields)}."
            else:
                reply = "I analyzed your message but did not detect any new corrections to apply to the current form state."
        else:
            reply = (
                f"I have analyzed your interaction description and prepared the log details.\n\n"
                f"**HCP Identified**: Dr. {extracted['hcp_name']}\n"
                f"**Interaction Type**: {extracted['interaction_type']}\n"
                f"**Sentiment**: {extracted['sentiment']}\n"
                f"**Topics**: {', '.join(extracted['topics'])}\n"
                f"**Materials**: {materials_str}\n\n"
                f"I have pre-populated the interaction details and triggered the compliance rules checker."
            )
        
        return {
            "reply": reply,
            "extracted_data": extracted,
            "compliance_checks": compliance,
            "suggested_follow_ups": follow_ups
        }
        
    else:
        # --- PATH B: SYSTEMATIC LANGGRAPH FLOW WITH GROQ ---
        try:
            # Initialize ChatGroq LLM
            llm = ChatGroq(
                model_name="llama-3.3-70b-versatile",
                groq_api_key=settings.GROQ_API_KEY,
                temperature=0.1
            )
            
            # Use structured output parsing directly on llama-3.3-70b-versatile
            structured_llm = llm.with_structured_output(ExtractedInteractionData)
            
            # Construct messages with system prompt instructing on current_form
            messages = []
            system_msg = (
                "You are an AI assistant for a pharmaceutical sales CRM. "
                "Your task is to extract structured interaction data from a conversation."
            )
            if current_form:
                system_msg += (
                    f"\nThe current form state is:\n{json.dumps(current_form, indent=2)}\n"
                    "The user is providing a correction or update to this form. "
                    "Incorporate their changes/corrections into the form state and return the updated, merged form state. "
                    "If the user changes the HCP name, clear the hcp_id or find/provide the new name so it can be resolved. "
                    "Make sure to retain other fields that are not changed by the correction."
                )
            messages.append(SystemMessage(content=system_msg))
            messages.append(HumanMessage(content=user_message))
            
            data_res = structured_llm.invoke(messages)
            
            # Map Pydantic model to dictionary
            extracted = {
                "hcp_name": data_res.hcp_name or "Sarah Jenkins",
                "interaction_type": data_res.interaction_type or "In-person",
                "date_time": data_res.date_time or datetime.datetime.utcnow().isoformat(),
                "attendees": data_res.attendees or [],
                "topics": data_res.topics or [],
                "materials": data_res.materials or [],
                "sentiment": data_res.sentiment or "Neutral",
                "outcomes": data_res.outcomes or "HCP was receptive to information.",
                "follow_ups": data_res.follow_ups or "No follow-up action specified.",
                "summary": data_res.summary or ""
            }
            
            # Apply smart merge with current_form if present
            if current_form:
                # 1. HCP Name
                hcp_mentioned = any(kw in user_message.lower() for kw in ["hcp", "dr.", "dr ", "doctor", "physician", "sarah", "jenkins", "robert", "chen", "lisa", "cuddy"])
                if not hcp_mentioned:
                    baseline_hcp_id = current_form.get("hcp_id")
                    baseline_hcp_name = None
                    if baseline_hcp_id:
                        db = get_db_session()
                        try:
                            h_id = int(baseline_hcp_id)
                            db_hcp = db.query(HCP).filter(HCP.id == h_id).first()
                            if db_hcp:
                                baseline_hcp_name = db_hcp.name
                        except:
                            pass
                        finally:
                            db.close()
                    if baseline_hcp_name:
                        extracted["hcp_name"] = baseline_hcp_name

                # 2. Interaction Type
                int_mentioned = any(kw in user_message.lower() for kw in ["call", "phone", "telephonic", "virtual", "zoom", "teams", "video", "online", "email", "written", "lunch", "dinner", "breakfast", "meal", "learn", "in-person", "visit", "meeting"])
                if not int_mentioned:
                    extracted["interaction_type"] = current_form.get("interaction_type") or "In-person"

                # 3. Sentiment
                sent_mentioned = any(kw in user_message.lower() for kw in ["positive", "happy", "excited", "liked", "impressed", "great", "skeptical", "concerned", "worried", "hesitant", "doubt", "negative", "disliked", "complained", "bad", "angry", "neutral", "sentiment"])
                if not sent_mentioned:
                    extracted["sentiment"] = current_form.get("sentiment") or "Neutral"

                # 4. Materials/Samples
                mat_mentioned = any(kw in user_message.lower() for kw in ["sample", "pack", "brochure", "literature", "quantity", "qty", "material", "study", "paper"]) or any(c.isdigit() for c in user_message)
                if not mat_mentioned:
                    baseline_mats = []
                    m_val = current_form.get("materials")
                    if isinstance(m_val, str) and m_val.strip():
                        try:
                            baseline_mats = json.loads(m_val)
                        except:
                            pass
                    elif isinstance(m_val, list):
                        baseline_mats = m_val
                    extracted["materials"] = baseline_mats

                # 5. Topics
                topics_mentioned = any(kw in user_message.lower() for kw in ["topic", "discuss", "efficacy", "safety", "trial", "study", "pricing", "formulary", "cardioxa", "cost", "coverage"])
                if not topics_mentioned:
                    baseline_topics = []
                    t_val = current_form.get("topics")
                    if isinstance(t_val, str) and t_val.strip():
                        baseline_topics = [x.strip() for x in t_val.split(",") if x.strip()]
                    elif isinstance(t_val, list):
                        baseline_topics = t_val
                    extracted["topics"] = baseline_topics

                # 6. Attendees
                attendees_mentioned = any(kw in user_message.lower() for kw in ["attendee", "joined", "with", "present", "alone"])
                if not attendees_mentioned:
                    baseline_attendees = []
                    a_val = current_form.get("attendees")
                    if isinstance(a_val, str) and a_val.strip():
                        baseline_attendees = [x.strip() for x in a_val.split(",") if x.strip()]
                    elif isinstance(a_val, list):
                        baseline_attendees = a_val
                    extracted["attendees"] = baseline_attendees

                # 7. Follow-ups
                followups_mentioned = any(kw in user_message.lower() for kw in ["follow", "schedule", "send", "email", "call", "next"])
                if not followups_mentioned:
                    extracted["follow_ups"] = current_form.get("follow_ups") or "No follow-up action specified."

                # 8. Outcomes
                outcomes_mentioned = any(kw in user_message.lower() for kw in ["outcome", "result", "agree", "decide", "prescribe", "receptive", "skeptic"])
                if not outcomes_mentioned:
                    extracted["outcomes"] = current_form.get("outcomes") or "HCP was receptive to information."

            # Clean up HCP name (strip Dr. prefix)
            name_clean = extracted["hcp_name"].strip()
            name_clean = re.sub(r'^(dr\.|doctor|dr)\s+', '', name_clean, flags=re.IGNORECASE).strip()
            
            # Look up or create the HCP in database
            db = get_db_session()
            try:
                db_hcp = db.query(HCP).filter(HCP.name.ilike(f"%{name_clean}%")).first()
                if not db_hcp:
                    db_hcp = HCP(
                        name=name_clean,
                        specialty="Cardiology",
                        institution="General Medical Center",
                        email=f"{name_clean.lower().replace(' ', '.')}@medical.org",
                        phone="555-0199",
                        consent_status=True,
                        max_samples_allowed=5
                    )
                    db.add(db_hcp)
                    db.commit()
                    db.refresh(db_hcp)
                
                extracted["hcp_id"] = db_hcp.id
                extracted["hcp_name"] = db_hcp.name # Use DB canonical name
                
                # Normalize materials list (e.g. rename brochure/sample)
                normalized_materials = []
                for mat in extracted["materials"]:
                    if not isinstance(mat, dict):
                        continue
                    m_name = mat.get("name", "").lower()
                    m_qty = mat.get("quantity", 1)
                    if "brochure" in m_name:
                        normalized_materials.append({"name": "Cardioxa Clinical Brochure", "quantity": m_qty})
                    elif "sample" in m_name or "pack" in m_name:
                        normalized_materials.append({"name": "Cardioxa 10mg Sample Pack", "quantity": m_qty})
                    else:
                        normalized_materials.append({"name": mat.get("name", "Cardioxa 10mg Sample Pack"), "quantity": m_qty})
                extracted["materials"] = normalized_materials
                
                # Execute compliance checks
                checker_res = compliance_consent_checker.invoke({
                    "hcp_id": db_hcp.id,
                    "topics": extracted["topics"],
                    "materials": extracted["materials"]
                })
                checker_data = json.loads(checker_res)
                compliance = checker_data.get("logs", [])
            finally:
                db.close()
                
            # Populate suggested follow-ups dynamically if LLM did not provide any
            suggested_follow_ups = []
            due_date = (datetime.datetime.utcnow() + datetime.timedelta(days=7)).date().isoformat()
            if extracted["follow_ups"] and extracted["follow_ups"] != "No follow-up action specified.":
                suggested_follow_ups.append({
                    "action": extracted["follow_ups"],
                    "due_date": due_date,
                    "reason": "Address prompt outcome."
                })
            else:
                suggested_follow_ups.append({
                    "action": "Follow-up office visit",
                    "due_date": due_date,
                    "reason": "Assess patient feedback on samples distributed."
                })
                
            if current_form:
                updated_fields = []
                
                # Compare HCP Name
                baseline_hcp_id = current_form.get("hcp_id")
                baseline_hcp_name = None
                if baseline_hcp_id:
                    db = get_db_session()
                    try:
                        h_id = int(baseline_hcp_id)
                        db_hcp = db.query(HCP).filter(HCP.id == h_id).first()
                        if db_hcp:
                            baseline_hcp_name = db_hcp.name
                    except:
                        pass
                    finally:
                        db.close()
                
                if extracted["hcp_name"] != baseline_hcp_name:
                    updated_fields.append(f"HCP to Dr. {extracted['hcp_name']}")
                
                if extracted["interaction_type"] != current_form.get("interaction_type"):
                    updated_fields.append(f"Interaction Type to {extracted['interaction_type']}")
                
                if extracted["sentiment"] != current_form.get("sentiment"):
                    updated_fields.append(f"Sentiment to {extracted['sentiment']}")
                
                # Compare materials
                baseline_mats = []
                m_val = current_form.get("materials")
                if isinstance(m_val, str) and m_val.strip():
                    try:
                        baseline_mats = json.loads(m_val)
                    except:
                        pass
                elif isinstance(m_val, list):
                    baseline_mats = m_val
                
                if json.dumps(extracted["materials"]) != json.dumps(baseline_mats):
                    qty_val = None
                    for mat in extracted["materials"]:
                        for b_mat in baseline_mats:
                            if mat.get("name") == b_mat.get("name") and mat.get("quantity") != b_mat.get("quantity"):
                                qty_val = mat.get("quantity")
                    if qty_val is not None:
                        updated_fields.append(f"sample quantity to {qty_val}")
                    else:
                        updated_fields.append("Materials/Samples")

                if extracted["follow_ups"] != current_form.get("follow_ups"):
                    updated_fields.append("Follow-up action")

                if updated_fields:
                    reply = f"I have corrected the following fields in the form: {', '.join(updated_fields)}."
                else:
                    reply = "I processed the correction and verified the form fields are up to date."
            else:
                reply = (
                    f"I processed the log using llama-3.3-70b-versatile on Groq. The interaction with Dr. {extracted['hcp_name']} has been parsed.\n"
                    f"Structured data is loaded into the form."
                )
            
            return {
                "reply": reply,
                "extracted_data": extracted,
                "compliance_checks": compliance,
                "suggested_follow_ups": suggested_follow_ups
            }
            
        except Exception as e:
            # Log error and fallback gracefully
            print(f"Error executing Groq LLM: {e}. Falling back to local NLP parser.")
            extracted, compliance, follow_ups = advanced_mock_extraction(user_message, current_form)
            reply = f"System notice: Groq API error ({e}). Using local fallback parser to populate form fields."
            return {
                "reply": reply,
                "extracted_data": extracted,
                "compliance_checks": compliance,
                "suggested_follow_ups": follow_ups
            }
