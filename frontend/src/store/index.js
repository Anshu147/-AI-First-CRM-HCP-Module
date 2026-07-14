import { configureStore, createSlice, createAsyncThunk } from '@reduxjs/toolkit';

const API_BASE = 'http://localhost:8000/api';

// Async Thunks
export const fetchHcps = createAsyncThunk('crm/fetchHcps', async () => {
  const response = await fetch(`${API_BASE}/hcps/all`);
  if (!response.ok) throw new Error('Failed to fetch HCPs');
  return await response.json();
});

export const fetchInteractions = createAsyncThunk('crm/fetchInteractions', async () => {
  const response = await fetch(`${API_BASE}/interactions`);
  if (!response.ok) throw new Error('Failed to fetch interactions');
  return await response.json();
});

export const fetchFollowUps = createAsyncThunk('crm/fetchFollowUps', async () => {
  const response = await fetch(`${API_BASE}/follow-ups`);
  if (!response.ok) throw new Error('Failed to fetch follow-ups');
  return await response.json();
});

export const fetchComplianceLogs = createAsyncThunk('crm/fetchComplianceLogs', async () => {
  const response = await fetch(`${API_BASE}/compliance`);
  if (!response.ok) throw new Error('Failed to fetch compliance logs');
  return await response.json();
});

export const sendChatMessage = createAsyncThunk('crm/sendChatMessage', async (message, thunkAPI) => {
  const state = thunkAPI.getState();
  const current_form = state.crm.formData;
  const response = await fetch(`${API_BASE}/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message, current_form }),
  });
  if (!response.ok) throw new Error('Failed to send chat message');
  return await response.json();
});

export const logInteraction = createAsyncThunk('crm/logInteraction', async (interactionData) => {
  const response = await fetch(`${API_BASE}/interactions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(interactionData),
  });
  if (!response.ok) {
    const errorData = await response.json();
    throw new Error(errorData.detail || 'Failed to log interaction');
  }
  return await response.json();
});

export const editLoggedInteraction = createAsyncThunk('crm/editLoggedInteraction', async ({ id, updates }) => {
  const response = await fetch(`${API_BASE}/interactions/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(updates),
  });
  if (!response.ok) throw new Error('Failed to edit interaction');
  return await response.json();
});

export const toggleFollowUp = createAsyncThunk('crm/toggleFollowUp', async (id) => {
  const response = await fetch(`${API_BASE}/follow-ups/${id}/toggle`, {
    method: 'POST',
  });
  if (!response.ok) throw new Error('Failed to toggle follow-up');
  return await response.json();
});

// initial extracted form state
const initialFormState = {
  hcp_id: '',
  interaction_type: 'In-person',
  date_time: new Date().toISOString().substring(0, 16),
  attendees: '',
  topics: '',
  materials: '',
  sentiment: 'Neutral',
  outcomes: '',
  follow_ups: '',
  summary: '',
};

// CRM Slice
const crmSlice = createSlice({
  name: 'crm',
  initialState: {
    hcps: [],
    interactionsList: [],
    followUpsList: [],
    complianceLogsList: [],
    
    // Assistant chat state
    chatMessages: [
      { sender: 'assistant', text: "Hello! I'm your AI-CRM copilot. Describe your HCP interaction here in plain English (e.g. 'Met Dr. Sarah Jenkins today, gave her 3 samples of Cardioxa, she was very positive...'), and I'll parse it to fill the structured form on the left!" }
    ],
    
    // Structured form data
    formData: initialFormState,
    
    // Live feedback lists from LLM
    complianceChecks: [],
    suggestedFollowUps: [],
    
    // loading states
    status: {
      hcps: 'idle',
      interactions: 'idle',
      followUps: 'idle',
      chat: 'idle',
      logging: 'idle',
    },
    error: null,
  },
  reducers: {
    updateFormField: (state, action) => {
      const { field, value } = action.payload;
      state.formData[field] = value;
    },
    resetForm: (state) => {
      state.formData = {
        ...initialFormState,
        date_time: new Date().toISOString().substring(0, 16),
      };
      state.complianceChecks = [];
      state.suggestedFollowUps = [];
    },
    setFormDataFromAI: (state, action) => {
      const ext = action.payload;
      // Convert arrays back to form comma separated strings or JSON format
      state.formData = {
        hcp_id: ext.hcp_id || '',
        interaction_type: ext.interaction_type || 'In-person',
        date_time: ext.date_time ? ext.date_time.substring(0, 16) : new Date().toISOString().substring(0, 16),
        attendees: ext.attendees ? ext.attendees.join(', ') : '',
        topics: ext.topics ? ext.topics.join(', ') : '',
        materials: ext.materials ? JSON.stringify(ext.materials) : '',
        sentiment: ext.sentiment || 'Neutral',
        outcomes: ext.outcomes || '',
        follow_ups: ext.follow_ups || '',
        summary: ext.summary || '',
      };
    },
    applySuggestedFollowUp: (state, action) => {
      const { actionText, dueDate } = action.payload;
      state.formData.follow_ups = actionText;
    }
  },
  extraReducers: (builder) => {
    builder
      // Fetch HCPs
      .addCase(fetchHcps.pending, (state) => { state.status.hcps = 'loading'; })
      .addCase(fetchHcps.fulfilled, (state, action) => {
        state.status.hcps = 'succeeded';
        state.hcps = action.payload;
      })
      .addCase(fetchHcps.rejected, (state, action) => {
        state.status.hcps = 'failed';
        state.error = action.error.message;
      })
      
      // Fetch Interactions
      .addCase(fetchInteractions.pending, (state) => { state.status.interactions = 'loading'; })
      .addCase(fetchInteractions.fulfilled, (state, action) => {
        state.status.interactions = 'succeeded';
        state.interactionsList = action.payload;
      })
      
      // Fetch Follow-Ups
      .addCase(fetchFollowUps.fulfilled, (state, action) => {
        state.followUpsList = action.payload;
      })
      
      // Fetch Compliance Logs
      .addCase(fetchComplianceLogs.fulfilled, (state, action) => {
        state.complianceLogsList = action.payload;
      })

      // Send Chat Message
      .addCase(sendChatMessage.pending, (state, action) => {
        state.status.chat = 'loading';
        state.chatMessages.push({ sender: 'user', text: action.meta.arg });
      })
      .addCase(sendChatMessage.fulfilled, (state, action) => {
        state.status.chat = 'succeeded';
        const { reply, extracted_data, compliance_checks, suggested_follow_ups } = action.payload;
        state.chatMessages.push({ sender: 'assistant', text: reply });
        
        if (extracted_data) {
          // Pre-populate the form
          const ext = extracted_data;
          state.formData = {
            hcp_id: ext.hcp_id || '',
            interaction_type: ext.interaction_type || 'In-person',
            date_time: ext.date_time ? ext.date_time.substring(0, 16) : new Date().toISOString().substring(0, 16),
            attendees: ext.attendees ? ext.attendees.join(', ') : '',
            topics: ext.topics ? ext.topics.join(', ') : '',
            materials: ext.materials ? JSON.stringify(ext.materials, null, 2) : '',
            sentiment: ext.sentiment || 'Neutral',
            outcomes: ext.outcomes || '',
            follow_ups: ext.follow_ups || '',
            summary: ext.summary || '',
          };
        }
        
        state.complianceChecks = compliance_checks || [];
        state.suggestedFollowUps = suggested_follow_ups || [];
      })
      .addCase(sendChatMessage.rejected, (state, action) => {
        state.status.chat = 'failed';
        state.chatMessages.push({ sender: 'assistant', text: `Sorry, I encountered an error while processing your request: ${action.error.message}` });
      })
      
      // Log Interaction
      .addCase(logInteraction.pending, (state) => {
        state.status.logging = 'loading';
      })
      .addCase(logInteraction.fulfilled, (state) => {
        state.status.logging = 'succeeded';
      })
      .addCase(logInteraction.rejected, (state, action) => {
        state.status.logging = 'failed';
        state.error = action.error.message;
      });
  }
});

export const { updateFormField, resetForm, setFormDataFromAI, applySuggestedFollowUp } = crmSlice.actions;

export const store = configureStore({
  reducer: {
    crm: crmSlice.reducer,
  },
});
