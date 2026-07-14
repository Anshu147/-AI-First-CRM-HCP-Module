import React, { useState, useEffect, useRef } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import {
  Send, Bot, User, FileText, CheckCircle, AlertTriangle,
  Sparkles, ClipboardList, RefreshCw, AlertCircle, Calendar,
  ShieldCheck, Smile, HelpCircle, ArrowRight, Check, X
} from 'lucide-react';
import {
  fetchHcps,
  fetchInteractions,
  fetchFollowUps,
  fetchComplianceLogs,
  sendChatMessage,
  logInteraction,
  updateFormField,
  resetForm,
  applySuggestedFollowUp,
  toggleFollowUp
} from './store';

function App() {
  const dispatch = useDispatch();
  const messagesEndRef = useRef(null);

  // Redux state selector
  const {
    hcps,
    formData,
    chatMessages,
    complianceChecks,
    suggestedFollowUps,
    interactionsList,
    followUpsList,
    complianceLogsList,
    status
  } = useSelector((state) => state.crm);

  // Local state
  const [chatInput, setChatInput] = useState('');
  const [activeTab, setActiveTab] = useState('new'); // 'new' or 'history'
  const [showHcpModal, setShowHcpModal] = useState(false);
  const [hcpSearch, setHcpSearch] = useState('');
  const [notification, setNotification] = useState(null);

  // Load initial database records
  useEffect(() => {
    dispatch(fetchHcps());
    dispatch(fetchInteractions());
    dispatch(fetchFollowUps());
    dispatch(fetchComplianceLogs());
  }, [dispatch]);

  // Scroll to bottom of chat
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [chatMessages]);

  const handleSendChat = async (e) => {
    e.preventDefault();
    if (!chatInput.trim()) return;
    const resultAction = await dispatch(sendChatMessage(chatInput));
    if (sendChatMessage.fulfilled.match(resultAction)) {
      dispatch(fetchHcps());
    }
    setChatInput('');
  };

  const handleFormChange = (field, value) => {
    dispatch(updateFormField({ field, value }));
  };

  const handleApplySuggestion = (sug) => {
    dispatch(applySuggestedFollowUp({ actionText: sug.action }));
    showToast("AI follow-up suggestion applied!");
  };

  const handleHcpChange = (hcpId) => {
    handleFormChange('hcp_id', hcpId);

    // Automatically retrieve if active consent warning or details exist
    const selectedHcp = hcps.find(h => h.id === parseInt(hcpId));
    if (selectedHcp && !selectedHcp.consent_status) {
      showToast("Warning: This HCP has opted out of consent!", "error");
    }
  };

  const handleFormSubmit = async (e) => {
    e.preventDefault();
    if (!formData.hcp_id) {
      showToast("Please select an HCP", "error");
      return;
    }

    try {
      // Prepare payload (convert attendees and topics to lists)
      const payload = {
        hcp_id: parseInt(formData.hcp_id),
        interaction_type: formData.interaction_type,
        date_time: new Date(formData.date_time).toISOString(),
        attendees: JSON.stringify(formData.attendees.split(',').map(s => s.trim()).filter(Boolean)),
        topics: JSON.stringify(formData.topics.split(',').map(s => s.trim()).filter(Boolean)),
        materials: formData.materials.trim() ? formData.materials : JSON.stringify([]),
        sentiment: formData.sentiment,
        outcomes: formData.outcomes,
        follow_ups: formData.follow_ups,
        summary: formData.summary || `Logged interaction with Dr. ${hcps.find(h => h.id === parseInt(formData.hcp_id))?.name}`
      };

      const actionResult = await dispatch(logInteraction(payload));
      if (logInteraction.fulfilled.match(actionResult)) {
        showToast("Interaction logged successfully!");
        dispatch(resetForm());
        // Refresh tables
        dispatch(fetchInteractions());
        dispatch(fetchFollowUps());
        dispatch(fetchComplianceLogs());
      } else {
        showToast(actionResult.error.message || "Failed to log interaction", "error");
      }
    } catch (err) {
      showToast(err.message || "An unexpected error occurred", "error");
    }
  };

  const handleToggleFollowUp = async (id) => {
    await dispatch(toggleFollowUp(id));
    dispatch(fetchFollowUps());
    showToast("Follow-up status updated!");
  };

  const showToast = (message, type = 'success') => {
    setNotification({ message, type });
    setTimeout(() => setNotification(null), 4000);
  };

  // Compute stats
  const pendingFollowUpsCount = followUpsList.filter(f => f.status === 'PENDING').length;
  const passedComplianceCount = complianceLogsList.filter(l => l.status === 'PASSED').length;
  const totalComplianceChecks = complianceLogsList.length;
  const complianceScore = totalComplianceChecks > 0
    ? Math.round((passedComplianceCount / totalComplianceChecks) * 100)
    : 100;

  const selectedHcpDetails = hcps.find(h => h.id === parseInt(formData.hcp_id));

  // Filtered HCPs for modal search
  const filteredHcps = hcps.filter(h =>
    h.name.toLowerCase().includes(hcpSearch.toLowerCase()) ||
    h.specialty.toLowerCase().includes(hcpSearch.toLowerCase()) ||
    h.institution.toLowerCase().includes(hcpSearch.toLowerCase())
  );

  return (
    <div className="app-container">
      {/* Toast Notification */}
      {notification && (
        <div style={{
          position: 'fixed',
          top: '20px',
          right: '20px',
          background: notification.type === 'error' ? 'rgba(244, 63, 94, 0.95)' : 'rgba(16, 185, 129, 0.95)',
          border: '1px solid rgba(255, 255, 255, 0.1)',
          color: '#fff',
          padding: '12px 24px',
          borderRadius: '10px',
          boxShadow: '0 10px 15px -3px rgba(0, 0, 0, 0.3)',
          zIndex: 9999,
          display: 'flex',
          alignItems: 'center',
          gap: '8px',
          backdropFilter: 'blur(8px)',
          fontWeight: 500,
          animation: 'slideInUp 0.2s ease-out'
        }}>
          {notification.type === 'error' ? <AlertCircle size={18} /> : <CheckCircle size={18} />}
          {notification.message}
        </div>
      )}

      {/* Top Header */}
      <header className="dashboard-header">
        <div className="brand-section">
          <div className="brand-logo">
            <Sparkles size={20} color="#fff" />
          </div>
          <div>
            <h1 className="brand-title">CRM HCP Interaction Assistant</h1>
            <p style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>AI-First Life Sciences Module</p>
          </div>
          <span className="brand-badge">llama-3.3-70b-versatile</span>
        </div>

        {/* Global Stats */}
        <div className="header-metrics">
          <div className="metric-pill">
            <ShieldCheck size={16} color="var(--success-emerald)" />
            <span>Compliance Rating: <strong>{complianceScore}%</strong></span>
          </div>
          <div className="metric-pill">
            <ClipboardList size={16} color="var(--primary-teal)" />
            <span>Pending Tasks: <strong>{pendingFollowUpsCount}</strong></span>
          </div>

        </div>
      </header>

      {/* Main Grid */}
      <div className="dashboard-grid">

        {/* LEFT PANEL: Structured Form & Interactive Actions */}
        <div className="panel" style={{ height: 'auto', maxHeight: 'calc(100vh - 120px)' }}>
          <div className="panel-header">
            <div>
              <h2 className="panel-title">
                <FileText size={18} color="var(--primary-teal)" />
                Structured Interaction Log
              </h2>
              <p className="panel-subtitle">Review, modify, and commit interaction details</p>
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                onClick={() => setActiveTab('new')}
                className={`btn ${activeTab === 'new' ? 'btn-primary' : 'btn-secondary'}`}
                style={{ padding: '0.4rem 1rem', fontSize: '0.8rem' }}
              >
                Log Form
              </button>
              <button
                onClick={() => setActiveTab('history')}
                className={`btn ${activeTab === 'history' ? 'btn-primary' : 'btn-secondary'}`}
                style={{ padding: '0.4rem 1rem', fontSize: '0.8rem' }}
              >
                Logs History & Tasks
              </button>
            </div>
          </div>

          {activeTab === 'new' ? (
            <form onSubmit={handleFormSubmit} style={{ display: 'flex', flexDirection: 'column', height: '100%', overflow: 'hidden' }}>
              <div className="form-scrollable">

                {/* 1. COMPLIANCE LIVE CHECKING BANNER */}
                {(complianceChecks.length > 0 || (selectedHcpDetails && !selectedHcpDetails.consent_status)) && (
                  <div className={`compliance-banner ${(selectedHcpDetails && !selectedHcpDetails.consent_status) || complianceChecks.some(c => c.status === 'FAILED')
                    ? ''
                    : 'passed'
                    }`}>
                    <div className="compliance-header">
                      <span style={{ display: 'flex', alignItems: 'center', gap: '6px', color: (selectedHcpDetails && !selectedHcpDetails.consent_status) || complianceChecks.some(c => c.status === 'FAILED') ? 'var(--error-rose)' : 'var(--success-emerald)' }}>
                        <ShieldCheck size={16} />
                        PhRMA Code Compliance Engine
                      </span>
                      <span style={{ fontSize: '0.75rem', opacity: 0.8 }}>Live Checker</span>
                    </div>
                    <div className="compliance-list">
                      {selectedHcpDetails && !selectedHcpDetails.consent_status && (
                        <div className="compliance-item">
                          <span className="compliance-status-dot failed" />
                          <span><strong>Active Consent Check:</strong> Dr. {selectedHcpDetails.name} has opted out of marketing communications. Restricted!</span>
                        </div>
                      )}
                      {complianceChecks.map((check, idx) => (
                        <div key={idx} className="compliance-item">
                          <span className={`compliance-status-dot ${check.status.toLowerCase()}`} />
                          <span>
                            <strong>{check.rule_name}:</strong> {check.details}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* 2. FORM GRID */}
                <div className="form-grid">

                  {/* HCP Field */}
                  <div className="form-group">
                    <label className="form-label">
                      HCP Selection *
                    </label>
                    <div style={{ display: 'flex', gap: '8px' }}>
                      <select
                        className="form-select"
                        value={formData.hcp_id}
                        onChange={(e) => handleHcpChange(e.target.value)}
                        style={{ flex: 1 }}
                        required
                      >
                        <option value="">-- Choose HCP --</option>
                        {hcps.map(h => (
                          <option key={h.id} value={h.id}>
                            Dr. {h.name} ({h.specialty})
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={() => setShowHcpModal(true)}
                        className="btn btn-secondary"
                        style={{ padding: '0 0.85rem' }}
                        title="Search details"
                      >
                        <HelpCircle size={16} />
                      </button>
                    </div>
                    {selectedHcpDetails && (
                      <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', marginTop: '4px' }}>
                        Institution: {selectedHcpDetails.institution} | Max Allowed Samples: {selectedHcpDetails.max_samples_allowed}
                      </span>
                    )}
                  </div>

                  {/* Interaction Type */}
                  <div className="form-group">
                    <label className="form-label">Interaction Type</label>
                    <select
                      className="form-select"
                      value={formData.interaction_type}
                      onChange={(e) => handleFormChange('interaction_type', e.target.value)}
                    >
                      <option value="In-person">In-person Visit</option>
                      <option value="Virtual">Virtual / Tele-health</option>
                      <option value="Phone">Phone Call</option>
                      <option value="Email">Email Communication</option>
                      <option value="Lunch & Learn">Lunch & Learn Presentation</option>
                    </select>
                  </div>

                  {/* Date & Time */}
                  <div className="form-group">
                    <label className="form-label">Date & Time</label>
                    <input
                      type="datetime-local"
                      className="form-input"
                      value={formData.date_time}
                      onChange={(e) => handleFormChange('date_time', e.target.value)}
                    />
                  </div>

                  {/* Sentiment */}
                  <div className="form-group">
                    <label className="form-label">HCP Sentiment</label>
                    <div className="sentiment-group">
                      {['Positive', 'Neutral', 'Skeptical', 'Negative'].map((sent) => (
                        <label key={sent} className="sentiment-option">
                          <input
                            type="radio"
                            name="sentiment"
                            value={sent}
                            checked={formData.sentiment === sent}
                            onChange={() => handleFormChange('sentiment', sent)}
                          />
                          <div className="sentiment-box">
                            <span style={{ fontSize: '1rem' }}>
                              {sent === 'Positive' && '😊'}
                              {sent === 'Neutral' && '😐'}
                              {sent === 'Skeptical' && '🤔'}
                              {sent === 'Negative' && '☹️'}
                            </span>
                            <span>{sent}</span>
                          </div>
                        </label>
                      ))}
                    </div>
                  </div>

                  {/* Attendees */}
                  <div className="form-group">
                    <label className="form-label">Attendees (Comma separated)</label>
                    <input
                      type="text"
                      className="form-input"
                      placeholder="e.g. Dr. Jane Smith, Nurse Emily"
                      value={formData.attendees}
                      onChange={(e) => handleFormChange('attendees', e.target.value)}
                    />
                  </div>

                  {/* Topics Discussed */}
                  <div className="form-group">
                    <label className="form-label">Topics Discussed (Comma separated)</label>
                    <input
                      type="text"
                      className="form-input"
                      placeholder="e.g. Cardioxa Efficacy, Safety Concerns, Off-label indications"
                      value={formData.topics}
                      onChange={(e) => handleFormChange('topics', e.target.value)}
                    />
                  </div>

                  {/* Materials & Samples */}
                  <div className="form-group full-width">
                    <label className="form-label">
                      Distributed Materials & Samples (JSON List)
                    </label>
                    <textarea
                      className="form-textarea"
                      placeholder='e.g. [{"name": "Cardioxa 10mg Sample Pack", "quantity": 2}, {"name": "Clinical Trial Brochure", "quantity": 1}]'
                      value={formData.materials}
                      onChange={(e) => handleFormChange('materials', e.target.value)}
                      style={{ fontFamily: 'monospace', fontSize: '0.8rem' }}
                    />
                  </div>

                  {/* Outcomes & Discussion details */}
                  <div className="form-group full-width">
                    <label className="form-label">Interaction Outcomes</label>
                    <textarea
                      className="form-textarea"
                      placeholder="Detail the conclusions, key clinical arguments raised, and doctor reactions..."
                      value={formData.outcomes}
                      onChange={(e) => handleFormChange('outcomes', e.target.value)}
                    />
                  </div>

                  {/* Follow-ups */}
                  <div className="form-group full-width">
                    <label className="form-label">Scheduled Follow-ups</label>
                    <input
                      type="text"
                      className="form-input"
                      placeholder="e.g. Schedule another call in 5 days, Send latest clinical trial PDF"
                      value={formData.follow_ups}
                      onChange={(e) => handleFormChange('follow_ups', e.target.value)}
                    />
                  </div>

                  {/* AI summary */}
                  <div className="form-group full-width">
                    <label className="form-label">Interaction Summary (Auto-generated by AI)</label>
                    <textarea
                      className="form-textarea"
                      value={formData.summary}
                      onChange={(e) => handleFormChange('summary', e.target.value)}
                      placeholder="Short clinical summary..."
                    />
                  </div>

                </div>

                {/* 3. AI SUGGESTED FOLLOW-UPS SECTION */}
                {suggestedFollowUps.length > 0 && (
                  <div className="suggestions-card">
                    <div className="suggestions-header">
                      <Sparkles size={16} />
                      AI-Suggested Action Items
                    </div>
                    <div className="suggestions-list">
                      {suggestedFollowUps.map((sug, idx) => (
                        <div key={idx} className="suggestion-item" onClick={() => handleApplySuggestion(sug)}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <span className="suggestion-title">{sug.action}</span>
                            <span style={{ fontSize: '0.7rem', color: 'var(--accent-purple)', background: 'rgba(139, 92, 246, 0.1)', padding: '0.1rem 0.4rem', borderRadius: '4px' }}>
                              Due: {sug.due_date}
                            </span>
                          </div>
                          <p className="suggestion-desc">{sug.reason}</p>
                          <span style={{ fontSize: '0.7rem', color: 'var(--primary-teal)', display: 'flex', alignItems: 'center', gap: '3px', marginTop: '4px' }}>
                            Click to apply to follow-up field <ArrowRight size={10} />
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

              </div>

              {/* Form Buttons */}
              <div className="form-actions">
                <button type="button" onClick={() => dispatch(resetForm())} className="btn btn-secondary">
                  Clear Form
                </button>
                <button type="submit" className="btn btn-primary" disabled={status.logging === 'loading'}>
                  {status.logging === 'loading' ? 'Saving Log...' : 'Commit to CRM'}
                </button>
              </div>
            </form>
          ) : (
            // HISTORY TAB: Show historical interactions and tasks checklist
            <div className="form-scrollable" style={{ padding: '1.5rem' }}>
              <div style={{ marginBottom: '2rem' }}>
                <h3 style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '1rem', color: 'var(--primary-teal)', borderBottom: '1px solid var(--border-glass)', paddingBottom: '0.5rem' }}>
                  <ClipboardList size={18} />
                  Pending Follow-up Tasks Checklist
                </h3>
                {followUpsList.length === 0 ? (
                  <p style={{ color: 'var(--text-muted)', fontSize: '0.85rem', marginTop: '0.75rem' }}>No follow-up tasks scheduled.</p>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '8px', marginTop: '1rem' }}>
                    {followUpsList.map((f) => (
                      <div
                        key={f.id}
                        onClick={() => handleToggleFollowUp(f.id)}
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          background: 'rgba(17, 24, 39, 0.4)',
                          border: '1px solid var(--border-glass)',
                          padding: '10px 14px',
                          borderRadius: '8px',
                          cursor: 'pointer',
                          opacity: f.status === 'COMPLETED' ? 0.6 : 1,
                          transition: 'var(--transition-smooth)'
                        }}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                          <div style={{
                            width: '18px',
                            height: '18px',
                            borderRadius: '4px',
                            border: '1px solid var(--primary-teal)',
                            display: 'flex',
                            alignItems: 'center',
                            justifyContent: 'center',
                            background: f.status === 'COMPLETED' ? 'var(--primary-teal)' : 'transparent'
                          }}>
                            {f.status === 'COMPLETED' && <Check size={12} color="#fff" />}
                          </div>
                          <span style={{
                            fontSize: '0.85rem',
                            textDecoration: f.status === 'COMPLETED' ? 'line-through' : 'none',
                            color: f.status === 'COMPLETED' ? 'var(--text-muted)' : 'var(--text-primary)'
                          }}>
                            {f.action}
                          </span>
                        </div>
                        <span style={{ fontSize: '0.75rem', color: 'var(--text-secondary)' }}>
                          Due: {new Date(f.due_date).toLocaleDateString()}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h3 style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '1rem', color: 'var(--accent-purple)', borderBottom: '1px solid var(--border-glass)', paddingBottom: '0.5rem' }}>
                  <FileText size={18} />
                  Historical Interaction Logs
                </h3>
                {interactionsList.length === 0 ? (
                  <p style={{ color: 'var(--text-muted)', fontSize: '0.85rem', marginTop: '0.75rem' }}>No interactions logged yet.</p>
                ) : (
                  <table className="interactions-log-table">
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>HCP Name</th>
                        <th>Type</th>
                        <th>Sentiment</th>
                        <th>Summary</th>
                      </tr>
                    </thead>
                    <tbody>
                      {interactionsList.map((log) => (
                        <tr key={log.id}>
                          <td>{new Date(log.date_time).toLocaleDateString()}</td>
                          <td><strong>Dr. {log.hcp?.name || `ID: ${log.hcp_id}`}</strong></td>
                          <td>{log.interaction_type}</td>
                          <td>
                            <span className={`badge badge-sentiment-${log.sentiment}`}>
                              {log.sentiment}
                            </span>
                          </td>
                          <td style={{ color: 'var(--text-secondary)' }}>{log.summary || log.outcomes}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>

            </div>
          )}
        </div>

        {/* RIGHT PANEL: Chat Assistant */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">
                <Bot size={18} color="var(--accent-purple)" />
                AI Interaction Parser
              </h2>
              <p className="panel-subtitle">Transcribe or describe HCP visits in free text</p>
            </div>
            <span style={{
              fontSize: '0.75rem',
              padding: '0.2rem 0.5rem',
              background: 'rgba(139, 92, 246, 0.1)',
              color: 'var(--accent-purple)',
              border: '1px solid rgba(139, 92, 246, 0.2)',
              borderRadius: '4px'
            }}>Active</span>
          </div>

          <div className="chat-container">
            <div className="messages-list">
              {chatMessages.map((msg, i) => (
                <div key={i} className={`message-bubble ${msg.sender}`}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px', fontSize: '0.75rem', fontWeight: 600, color: msg.sender === 'user' ? '#e0f2fe' : 'var(--primary-teal)' }}>
                    {msg.sender === 'user' ? <User size={12} /> : <Bot size={12} />}
                    {msg.sender === 'user' ? 'Sales Rep' : 'AI Copilot'}
                  </div>
                  <div style={{ whiteSpace: 'pre-wrap' }}>{msg.text}</div>
                </div>
              ))}

              {/* Typing loader */}
              {status.chat === 'loading' && (
                <div className="message-bubble assistant">
                  <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '4px', fontSize: '0.75rem', fontWeight: 600, color: 'var(--primary-teal)' }}>
                    <Bot size={12} />
                    AI Copilot
                  </div>
                  <div className="type-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            <div className="chat-input-area">
              <form onSubmit={handleSendChat} className="chat-input-form">
                <input
                  type="text"
                  className="chat-input"
                  placeholder="Ask AI to log. e.g. 'Met Dr. Sarah, gave her 3 samples...'"
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  disabled={status.chat === 'loading'}
                />
                <button type="submit" className="send-btn" disabled={status.chat === 'loading' || !chatInput.trim()}>
                  <Send size={16} />
                </button>
              </form>
              <p style={{ fontSize: '0.7rem', color: 'var(--text-muted)', marginTop: '0.5rem', textAlign: 'center' }}>
                AI parsing automatically populates the structured CRM log form in real-time.
              </p>
            </div>
          </div>
        </div>

      </div>

      {/* HCP LOOKUP DETAIL MODAL */}
      {showHcpModal && (
        <div className="modal-overlay" onClick={() => setShowHcpModal(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()} style={{ padding: '2rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', borderBottom: '1px solid var(--border-glass)', paddingBottom: '1rem', marginBottom: '1.5rem' }}>
              <h3 style={{ fontSize: '1.2rem', display: 'flex', alignItems: 'center', gap: '8px' }}>
                <User size={20} color="var(--primary-teal)" />
                HCP Registry Database
              </h3>
              <button onClick={() => setShowHcpModal(false)} style={{ background: 'transparent', border: 'none', color: 'var(--text-secondary)', cursor: 'pointer' }}>
                <X size={20} />
              </button>
            </div>

            <input
              type="text"
              className="chat-input"
              placeholder="Search HCPs by name, specialty, or clinic..."
              value={hcpSearch}
              onChange={(e) => setHcpSearch(e.target.value)}
              style={{ width: '100%', marginBottom: '1.5rem' }}
            />

            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
              {filteredHcps.map((h) => (
                <div key={h.id} style={{
                  background: 'rgba(255, 255, 255, 0.02)',
                  border: '1px solid var(--border-glass)',
                  padding: '16px',
                  borderRadius: '12px',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center'
                }}>
                  <div>
                    <h4 style={{ color: 'var(--text-primary)', fontSize: '1rem' }}>Dr. {h.name}</h4>
                    <p style={{ color: 'var(--primary-teal)', fontSize: '0.8rem' }}>{h.specialty} @ {h.institution}</p>
                    <p style={{ color: 'var(--text-muted)', fontSize: '0.75rem', marginTop: '4px' }}>Email: {h.email} | Phone: {h.phone}</p>
                  </div>
                  <div style={{ textAlign: 'right', display: 'flex', flexDirection: 'column', gap: '6px', alignItems: 'flex-end' }}>
                    <span style={{
                      fontSize: '0.75rem',
                      padding: '0.2rem 0.5rem',
                      borderRadius: '4px',
                      background: h.consent_status ? 'rgba(16, 185, 129, 0.1)' : 'rgba(244, 63, 94, 0.1)',
                      color: h.consent_status ? 'var(--success-emerald)' : 'var(--error-rose)'
                    }}>
                      {h.consent_status ? 'Marketing Consented' : 'Opted Out'}
                    </span>
                    <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)' }}>
                      Max Samples: {h.max_samples_allowed}
                    </span>
                    <button
                      onClick={() => {
                        handleHcpChange(h.id);
                        setShowHcpModal(false);
                      }}
                      className="btn btn-primary"
                      style={{ padding: '0.25rem 0.75rem', fontSize: '0.75rem', marginTop: '6px' }}
                    >
                      Select HCP
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
