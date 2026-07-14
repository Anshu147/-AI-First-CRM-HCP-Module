import datetime
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from backend.database import Base

class HCP(Base):
    __tablename__ = "hcps"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    specialty = Column(String(100), nullable=False)
    institution = Column(String(150), nullable=False)
    email = Column(String(100), nullable=True)
    phone = Column(String(50), nullable=True)
    consent_status = Column(Boolean, default=True)
    max_samples_allowed = Column(Integer, default=5)  # Compliance check limit

    interactions = relationship("Interaction", back_populates="hcp", cascade="all, delete-orphan")
    compliance_logs = relationship("ComplianceLog", back_populates="hcp", cascade="all, delete-orphan")
    follow_ups = relationship("FollowUp", back_populates="hcp", cascade="all, delete-orphan")

class Interaction(Base):
    __tablename__ = "interactions"

    id = Column(Integer, primary_key=True, index=True)
    hcp_id = Column(Integer, ForeignKey("hcps.id", ondelete="CASCADE"), nullable=False)
    interaction_type = Column(String(50), nullable=False)  # In-person, Virtual, etc.
    date_time = Column(DateTime, default=datetime.datetime.utcnow)
    attendees = Column(Text, nullable=True)  # JSON or comma-separated names
    topics = Column(Text, nullable=True)     # JSON or comma-separated topics
    materials = Column(Text, nullable=True)   # JSON string describing samples/materials distributed
    sentiment = Column(String(20), nullable=True)  # Positive, Neutral, Skeptical, Negative
    outcomes = Column(Text, nullable=True)
    follow_ups = Column(Text, nullable=True)  # Text field from the form
    summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    hcp = relationship("HCP", back_populates="interactions")
    compliance_logs = relationship("ComplianceLog", back_populates="interaction", cascade="all, delete-orphan")
    follow_up_details = relationship("FollowUp", back_populates="interaction", cascade="all, delete-orphan")

class ComplianceLog(Base):
    __tablename__ = "compliance_logs"

    id = Column(Integer, primary_key=True, index=True)
    interaction_id = Column(Integer, ForeignKey("interactions.id", ondelete="CASCADE"), nullable=True)
    hcp_id = Column(Integer, ForeignKey("hcps.id", ondelete="CASCADE"), nullable=False)
    rule_name = Column(String(100), nullable=False)
    status = Column(String(20), nullable=False)  # PASSED, WARNING, FAILED
    details = Column(Text, nullable=True)
    checked_at = Column(DateTime, default=datetime.datetime.utcnow)

    hcp = relationship("HCP", back_populates="compliance_logs")
    interaction = relationship("Interaction", back_populates="compliance_logs")

class FollowUp(Base):
    __tablename__ = "follow_ups"

    id = Column(Integer, primary_key=True, index=True)
    interaction_id = Column(Integer, ForeignKey("interactions.id", ondelete="CASCADE"), nullable=False)
    hcp_id = Column(Integer, ForeignKey("hcps.id", ondelete="CASCADE"), nullable=False)
    action = Column(Text, nullable=False)
    due_date = Column(DateTime, nullable=False)
    status = Column(String(20), default="PENDING")  # PENDING, COMPLETED
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    hcp = relationship("HCP", back_populates="follow_ups")
    interaction = relationship("Interaction", back_populates="follow_up_details")
