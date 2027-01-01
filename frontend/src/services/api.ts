import { Scheme, ChatMessage, EligibilityResponse, ContradictionItem, DocumentItem } from '../types';

const API_BASE = '/api/v1';

export const api = {
  async getSchemes(category?: string, jurisdiction?: string, search?: string): Promise<Scheme[]> {
    const params = new URLSearchParams();
    if (category) params.append('category', category);
    if (jurisdiction) params.append('jurisdiction', jurisdiction);
    if (search) params.append('search', search);

    const res = await fetch(`${API_BASE}/schemes?${params.toString()}`);
    if (!res.ok) throw new Error('Failed to fetch schemes');
    return res.json();
  },

  async getSchemeDetails(code: string): Promise<any> {
    const res = await fetch(`${API_BASE}/schemes/${code}`);
    if (!res.ok) throw new Error('Failed to fetch scheme details');
    return res.json();
  },

  async sendChatMessage(query: string, preferredLanguage: string = 'ta', schemeFilter?: string, conversationId?: string) {
    const res = await fetch(`${API_BASE}/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        preferred_language: preferredLanguage,
        scheme_filter: schemeFilter || null,
        conversation_id: conversationId || null
      })
    });
    if (!res.ok) throw new Error('Failed to process message');
    return res.json();
  },

  async evaluateEligibility(schemeCode: string, userProfile: Record<string, any>, preferredLanguage: string = 'en'): Promise<EligibilityResponse> {
    const res = await fetch(`${API_BASE}/eligibility/evaluate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        scheme_code: schemeCode,
        user_profile: userProfile,
        preferred_language: preferredLanguage
      })
    });
    if (!res.ok) throw new Error('Failed to evaluate eligibility');
    return res.json();
  },

  async getContradictions(schemeCode?: string): Promise<ContradictionItem[]> {
    const url = schemeCode ? `${API_BASE}/contradictions/scheme/${schemeCode}` : `${API_BASE}/contradictions`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to fetch contradictions');
    return res.json();
  },

  async getDocuments(schemeCode?: string): Promise<DocumentItem[]> {
    const params = new URLSearchParams();
    if (schemeCode) params.append('scheme_code', schemeCode);
    const res = await fetch(`${API_BASE}/documents?${params.toString()}`);
    if (!res.ok) throw new Error('Failed to fetch documents');
    return res.json();
  },

  async getAdminStats(): Promise<any> {
    const res = await fetch(`${API_BASE}/admin/stats`);
    if (!res.ok) throw new Error('Failed to fetch admin stats');
    return res.json();
  }
};
