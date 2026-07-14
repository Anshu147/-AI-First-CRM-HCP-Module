from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

# HCP schemas
class HCPBase(BaseModel):
    name: str
    specialty: str
    institution: str
    email: Optional[str] = None
    phone: Optional[str] = None
    consent_status: bool = True
    max_samples_allowed: int = 5

class HCPCreate(HCPBase):
    pass

class HCPOut(HCPBase):
    id: int

    class Config:
        from_attributes = True

# Interaction schemas
class InteractionBase(BaseModel):
    hcp_id: int
    interaction_type: str
    date_time: datetime
    attendees: Optional[str] = None  # JSON/comma separated names
    topics: Optional[str] = None     # JSON/comma separated topics
    materials: Optional[str] = None   # JSON string describing materials/samples
    sentiment: Optional[str] = None  # Positive, Neutral, Skeptical, Negative
    outcomes: Optional[str] = None
    follow_ups: Optional[str] = None
    summary: Optional[str] = None

class InteractionCreate(InteractionBase):
    pass

class InteractionUpdate(BaseModel):
    hcp_id: Optional[int] = None
    interaction_type: Optional[str] = None
    date_time: Optional[datetime] = None
    attendees: Optional[str] = None
    topics: Optional[str] = None
    materials: Optional[str] = None
    sentiment: Optional[str] = None
    outcomes: Optional[str] = None
    follow_ups: Optional[str] = None
    summary: Optional[str] = None

class InteractionOut(InteractionBase):
    id: int
    created_at: datetime
    hcp: Optional[HCPOut] = None

    class Config:
        from_attributes = True

# Compliance schemas
class ComplianceLogBase(BaseModel):
    hcp_id: int
    interaction_id: Optional[int] = None
    rule_name: str
    status: str
    details: Optional[str] = None

class ComplianceLogOut(ComplianceLogBase):
    id: int
    checked_at: datetime

    class Config:
        from_attributes = True

# FollowUp schemas
class FollowUpBase(BaseModel):
    interaction_id: int
    hcp_id: int
    action: str
    due_date: datetime
    status: str = "PENDING"

class FollowUpCreate(BaseModel):
    hcp_id: int
    action: str
    due_date: datetime

class FollowUpOut(FollowUpBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

# Chat & LLM parsing schemas
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = "default"
    current_form: Optional[Dict[str, Any]] = None

class ExtractedInteractionData(BaseModel):
    hcp_id: Optional[int] = Field(None, description="The database ID of the identified HCP")
    hcp_name: Optional[str] = Field(None, description="The name of the Healthcare Professional (HCP)")
    interaction_type: Optional[str] = Field(None, description="Type of interaction (e.g. In-person, Virtual, Email, Phone, Lunch & Learn)")
    date_time: Optional[str] = Field(None, description="ISO date and time of the interaction")
    attendees: Optional[List[str]] = Field(None, description="Names of other attendees present besides the main HCP and rep")
    topics: Optional[List[str]] = Field(None, description="Clinical/business topics discussed (e.g. Cardioxa, side effects, study data)")
    materials: Optional[List[Dict[str, Any]]] = Field(None, description="List of samples or materials distributed, each with 'name' and 'quantity' (e.g., {'name': 'Cardioxa Sample Pack', 'quantity': 2})")
    sentiment: Optional[str] = Field(None, description="The general sentiment of the HCP (Positive, Neutral, Skeptical, Negative)")
    outcomes: Optional[str] = Field(None, description="Direct decisions or key outcomes from the meeting")
    follow_ups: Optional[str] = Field(None, description="Immediate next steps or scheduled follow-ups")
    summary: Optional[str] = Field(None, description="A short, professional summary of the interaction")

class ChatResponse(BaseModel):
    reply: str
    extracted_data: Optional[ExtractedInteractionData] = None
    compliance_checks: Optional[List[Dict[str, Any]]] = None
    suggested_follow_ups: Optional[List[Dict[str, Any]]] = None
