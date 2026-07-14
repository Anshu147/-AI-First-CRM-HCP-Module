import json
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from typing import List, Dict, Any, Optional
from datetime import datetime

from backend.config import settings
from backend.database import engine, Base, get_db
from backend.models import HCP, Interaction, ComplianceLog, FollowUp
import backend.schemas as schemas
from backend.agent import run_agent_workflow, log_interaction, edit_interaction, schedule_follow_up

# Create database tables
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AI-First CRM HCP Module Backend",
    description="FastAPI + LangGraph backend for pharma field representatives to log interactions.",
    version="1.0.0"
)

# Enable CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------------------------------------------
# DATABASE SEEDING
# -------------------------------------------------------------
def seed_initial_data(db: Session):
    # Check if HCPs already exist
    if db.query(HCP).count() > 0:
        return
        
    hcps = [
        HCP(
            name="Sarah Jenkins",
            specialty="Cardiology",
            institution="Metropolitan Cardiology Center",
            email="s.jenkins@metrocardio.org",
            phone="555-0143",
            consent_status=True,
            max_samples_allowed=5
        ),
        HCP(
            name="Robert Chen",
            specialty="Oncology",
            institution="St. Jude Oncology Clinic",
            email="robert.chen@stjude.org",
            phone="555-0178",
            consent_status=True,
            max_samples_allowed=2
        ),
        HCP(
            name="Lisa Cuddy",
            specialty="Endocrinology",
            institution="Princeton-Plainsboro Teaching Hospital",
            email="lcuddy@ppth.org",
            phone="555-0199",
            consent_status=False,  # Undergoes consent failure warning!
            max_samples_allowed=3
        )
    ]
    
    db.add_all(hcps)
    db.commit()

# Run seed on startup
db = SessionLocal = next(get_db())
try:
    seed_initial_data(db)
except Exception as e:
    print(f"Error seeding database: {e}")

# -------------------------------------------------------------
# API ROUTES
# -------------------------------------------------------------

@app.get("/api/health")
def health_check():
    return {"status": "healthy", "database": engine.name, "timestamp": datetime.utcnow().isoformat()}

@app.post("/api/chat", response_model=schemas.ChatResponse)
def chat_assistant(request: schemas.ChatRequest):
    """
    Exposes conversational interface to parse natural language descriptions
    and return structured outputs + compliance checks.
    """
    try:
        res = run_agent_workflow(request.message, session_id=request.session_id, current_form=request.current_form)
        return res
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Agent workflow error: {str(e)}")

@app.get("/api/hcps/all", response_model=List[schemas.HCPOut])
def get_all_hcps(db: Session = Depends(get_db)):
    return db.query(HCP).all()

@app.get("/api/hcps", response_model=List[schemas.HCPOut])
def search_hcps(query: str, db: Session = Depends(get_db)):
    return db.query(HCP).filter(
        (HCP.name.ilike(f"%{query}%")) |
        (HCP.specialty.ilike(f"%{query}%")) |
        (HCP.institution.ilike(f"%{query}%"))
    ).all()

@app.post("/api/hcps", response_model=schemas.HCPOut)
def create_hcp(hcp: schemas.HCPCreate, db: Session = Depends(get_db)):
    db_hcp = HCP(**hcp.model_dump())
    db.add(db_hcp)
    db.commit()
    db.refresh(db_hcp)
    return db_hcp

@app.get("/api/interactions", response_model=List[schemas.InteractionOut])
def get_interactions(db: Session = Depends(get_db)):
    return db.query(Interaction).order_by(Interaction.created_at.desc()).all()

@app.post("/api/interactions", response_model=schemas.InteractionOut)
def create_interaction(interaction: schemas.InteractionCreate, db: Session = Depends(get_db)):
    """
    Logs an interaction manually, runs compliance rules, and creates follow-ups.
    """
    hcp = db.query(HCP).filter(HCP.id == interaction.hcp_id).first()
    if not hcp:
        raise HTTPException(status_code=404, detail="HCP not found")
        
    db_interaction = Interaction(
        hcp_id=interaction.hcp_id,
        interaction_type=interaction.interaction_type,
        date_time=interaction.date_time,
        attendees=interaction.attendees,
        topics=interaction.topics,
        materials=interaction.materials,
        sentiment=interaction.sentiment,
        outcomes=interaction.outcomes,
        follow_ups=interaction.follow_ups,
        summary=interaction.summary
    )
    db.add(db_interaction)
    db.commit()
    db.refresh(db_interaction)
    
    # Run compliance checking tool logic
    topics_list = json.loads(interaction.topics or "[]")
    materials_list = json.loads(interaction.materials or "[]")
    
    # Simple manual run of compliance check to log to DB
    # Active Consent check
    log_consent = ComplianceLog(
        hcp_id=hcp.id,
        interaction_id=db_interaction.id,
        rule_name="HCP Active Consent Check",
        status="PASSED" if hcp.consent_status else "FAILED",
        details="HCP has valid active consent." if hcp.consent_status else "HCP has opted out or lacks active marketing consent."
    )
    db.add(log_consent)
    
    # Max samples check
    total_samples = sum(int(m.get("quantity", 0)) for m in materials_list if "sample" in m.get("name", "").lower() or "pack" in m.get("name", "").lower())
    log_samples = ComplianceLog(
        hcp_id=hcp.id,
        interaction_id=db_interaction.id,
        rule_name="Sample Distribution Quantity Limit",
        status="PASSED" if total_samples <= hcp.max_samples_allowed else "FAILED",
        details=f"Distributed {total_samples} samples, within limit of {hcp.max_samples_allowed}." if total_samples <= hcp.max_samples_allowed else f"Distributed {total_samples} samples, exceeding limit of {hcp.max_samples_allowed}."
    )
    db.add(log_samples)
    
    # Off label check
    off_label = any("off-label" in str(topic).lower() for topic in topics_list)
    log_off_label = ComplianceLog(
        hcp_id=hcp.id,
        interaction_id=db_interaction.id,
        rule_name="Approved Indications Review",
        status="WARNING" if off_label else "PASSED",
        details=f"Detected discussion of potential off-label uses." if off_label else "Discussion topics aligned with approved product indications."
    )
    db.add(log_off_label)
    db.commit()
    
    # Automatically schedule a follow-up if text is present
    if interaction.follow_ups and len(interaction.follow_ups.strip()) > 3:
        follow_up_action = interaction.follow_ups
        due_date = datetime.utcnow()
        # Parse potential dates or add 7 days
        due_date = datetime(due_date.year, due_date.month, due_date.day)  # Reset time
        follow_up = FollowUp(
            interaction_id=db_interaction.id,
            hcp_id=interaction.hcp_id,
            action=follow_up_action,
            due_date=due_date,
            status="PENDING"
        )
        db.add(follow_up)
        db.commit()
        
    return db_interaction

@app.put("/api/interactions/{interaction_id}", response_model=schemas.InteractionOut)
def update_interaction(interaction_id: int, updates: schemas.InteractionUpdate, db: Session = Depends(get_db)):
    """
    Modifies an existing logged interaction's fields.
    """
    db_interaction = db.query(Interaction).filter(Interaction.id == interaction_id).first()
    if not db_interaction:
        raise HTTPException(status_code=404, detail="Interaction not found")
        
    for k, v in updates.model_dump(exclude_unset=True).items():
        setattr(db_interaction, k, v)
        
    db.commit()
    db.refresh(db_interaction)
    return db_interaction

@app.get("/api/compliance", response_model=List[schemas.ComplianceLogOut])
def get_compliance_logs(db: Session = Depends(get_db)):
    return db.query(ComplianceLog).order_by(ComplianceLog.checked_at.desc()).all()

@app.get("/api/follow-ups", response_model=List[schemas.FollowUpOut])
def get_follow_ups(db: Session = Depends(get_db)):
    return db.query(FollowUp).order_by(FollowUp.due_date.asc()).all()

@app.post("/api/follow-ups", response_model=schemas.FollowUpOut)
def create_follow_up(follow_up: schemas.FollowUpCreate, db: Session = Depends(get_db)):
    # Find latest interaction for this HCP to link
    latest_interaction = db.query(Interaction).filter(Interaction.hcp_id == follow_up.hcp_id).order_by(Interaction.created_at.desc()).first()
    if not latest_interaction:
        raise HTTPException(status_code=400, detail="Cannot schedule follow-up: No previous interactions found for this HCP to link.")
        
    db_follow_up = FollowUp(
        interaction_id=latest_interaction.id,
        hcp_id=follow_up.hcp_id,
        action=follow_up.action,
        due_date=follow_up.due_date,
        status="PENDING"
    )
    db.add(db_follow_up)
    db.commit()
    db.refresh(db_follow_up)
    return db_follow_up

@app.post("/api/follow-ups/{follow_up_id}/toggle")
def toggle_follow_up_status(follow_up_id: int, db: Session = Depends(get_db)):
    follow_up = db.query(FollowUp).filter(FollowUp.id == follow_up_id).first()
    if not follow_up:
        raise HTTPException(status_code=404, detail="Follow-up not found")
    follow_up.status = "COMPLETED" if follow_up.status == "PENDING" else "PENDING"
    db.commit()
    return {"status": "SUCCESS", "new_status": follow_up.status}

@app.post("/api/seed")
def force_seed(db: Session = Depends(get_db)):
    seed_initial_data(db)
    return {"status": "SUCCESS", "message": "Database seeded with HCP profiles."}
