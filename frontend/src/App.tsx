import React, { useState, useEffect } from 'react';
import { api } from './services/api';
import { Scheme, ChatMessage, EligibilityResponse, ContradictionItem, DocumentItem } from './types';

const I18N: Record<string, any> = {
  en: {
    appTitle: "Evidence-Grounded Multilingual Welfare Assistant",
    subTitle: "Reliable, Verified Government Scheme Information with Claim-Level Evidence",
    navChat: "AI Assistant",
    navSchemes: "Schemes Directory",
    navEligibility: "Eligibility Checker",
    navDocs: "Document Versions",
    navContradictions: "Contradiction Detection",
    navAdmin: "Admin Governance",
    inputPlaceholder: "Ask anything about government schemes in Tamil, English, or Hindi...",
    sendBtn: "Ask Assistant",
    samplePrompt1: "What is the monthly stipend for Pudhumai Penn scheme?",
    samplePrompt2: "PM-KISAN eligibility and exclusion criteria?",
    samplePrompt3: "CMCHIS income ceiling and hospital coverage?",
    abstentionNotice: "Evidence-Aware Abstention Triggered",
    citationsTitle: "Authoritative Document Citations",
    claimsTitle: "Claim-Level Evidence Verification Breakdown",
    eligibilityTitle: "Deterministic Scheme Eligibility Screening",
  },
  ta: {
    appTitle: "அரசு நலத்திட்டங்கள் மற்றும் பொது சேவைக்கான AI உதவியாளர்",
    subTitle: "அதிகாரப்பூர்வ அரசாணைகள் மற்றும் ஆதாரங்களுடன் கூடிய உண்மைச் சரிபார்ப்பு அமைப்பு",
    navChat: "AI உதவியாளர்",
    navSchemes: "திட்டங்கள் பட்டியல்",
    navEligibility: "தகுதி அறிதல்",
    navDocs: "அரசாணை பதிப்புகள்",
    navContradictions: "முரண்பாடுகள் ஆய்வு",
    navAdmin: "நிர்வாகக் குழு",
    inputPlaceholder: "அரசு திட்டங்கள் குறித்து தமிழ் அல்லது ஆங்கிலத்தில் கேளுங்கள்...",
    sendBtn: "கேள்வி கேள்",
    samplePrompt1: "புதுமைப் பெண் திட்டத்தின் கல்வி உதவித்தொகை எவ்வளவு?",
    samplePrompt2: "உழவர் பாதுகாப்பு திட்டத்தின் விபத்து நிவாரண தொகை என்ன?",
    samplePrompt3: "முதலமைச்சரின் மருத்துவ காப்பீட்டு திட்டத்தின் வருமான வரம்பு என்ன?",
    abstentionNotice: "ஆதாரமின்மை காரணமாக பதில் வழங்குவது தவிர்க்கப்பட்டது",
    citationsTitle: "அதிகாரப்பூர்வ அரசாணை மேற்கோள்கள்",
    claimsTitle: "கூற்று வாரியான உண்மைச் சரிபார்ப்பு முடிவுகள்",
    eligibilityTitle: "திட்ட தகுதி மதிப்பீட்டு ஆய்வு",
  }
};

export default function App() {
  const [lang, setLang] = useState<'en' | 'ta' | 'hi'>('ta');
  const [activeTab, setActiveTab] = useState<'chat' | 'schemes' | 'eligibility' | 'documents' | 'contradictions' | 'admin'>('chat');
  const [schemes, setSchemes] = useState<Scheme[]>([]);
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [contradictions, setContradictions] = useState<ContradictionItem[]>([]);
  const [adminStats, setAdminStats] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  // Chat State
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      id: 'welcome',
      sender: 'assistant',
      content: lang === 'ta'
        ? "வணக்கம்! நான் தமிழ்நாடு மற்றும் மத்திய அரசின் அதிகாரப்பூர்வ அரசாணைகளின் அடிப்படையில் பதிலளிக்கும் AI உதவியாளர். புதுமைப் பெண் திட்டம், உழவர் பாதுகாப்பு, முதலமைச்சரின் விரிவான மருத்துவக் காப்பீடு (CMCHIS), PM-KISAN போன்ற திட்டங்கள் குறித்து ஏதேனும் சந்தேகங்களை கேட்கலாம்."
        : "Welcome! I am an evidence-grounded AI assistant retrieving facts directly from verified Tamil Nadu and Central government orders. Ask me about Pudhumai Penn, CMCHIS, PM-KISAN, Farmers Social Security, or Post-Matric Scholarships.",
      language: lang
    }
  ]);
  const [inputQuery, setInputQuery] = useState('');
  const [selectedSchemeFilter, setSelectedSchemeFilter] = useState('');

  // Eligibility Wizard State
  const [selectedEligibilityScheme, setSelectedEligibilityScheme] = useState('TN_PUDHUMAI_PENN');
  const [profileForm, setProfileForm] = useState<Record<string, any>>({
    gender: 'Female',
    school_type: 'Government School (Class 6-12)',
    enrolled_in_higher_education: true,
    annual_income: 100000,
    community: 'SC',
    owns_cultivable_land: true,
    paid_income_tax_last_year: false,
    is_regular_govt_employee: false,
    has_tn_ration_card: true,
    age: 35
  });
  const [eligibilityResult, setEligibilityResult] = useState<EligibilityResponse | null>(null);

  const t = I18N[lang] || I18N.en;

  useEffect(() => {
    loadInitialData();
  }, []);

  const loadInitialData = async () => {
    try {
      const [s, d, c, a] = await Promise.all([
        api.getSchemes(),
        api.getDocuments(),
        api.getContradictions(),
        api.getAdminStats()
      ]);
      setSchemes(s);
      setDocuments(d);
      setContradictions(c);
      setAdminStats(a);
    } catch (e) {
      console.error("Error loading initial data:", e);
    }
  };

  const handleSendMessage = async (queryText?: string) => {
    const query = queryText || inputQuery;
    if (!query.trim()) return;

    const userMsg: ChatMessage = {
      id: Date.now().toString(),
      sender: 'user',
      content: query,
      language: lang
    };
    setMessages(prev => [...prev, userMsg]);
    setInputQuery('');
    setLoading(true);

    try {
      const res = await api.sendChatMessage(query, lang, selectedSchemeFilter);
      const assistantMsg: ChatMessage = {
        id: res.message_id || Date.now().toString(),
        sender: 'assistant',
        content: res.response_text,
        language: res.response_language,
        is_abstained: res.is_abstained,
        abstention_reason: res.abstention_reason,
        verified_claims: res.verified_claims || [],
        citations: res.citations || []
      };
      setMessages(prev => [...prev, assistantMsg]);
    } catch (err) {
      setMessages(prev => [...prev, {
        id: Date.now().toString(),
        sender: 'assistant',
        content: "Network error communicating with government knowledge base.",
        language: 'en'
      }]);
    } finally {
      setLoading(false);
    }
  };

  const handleEvaluateEligibility = async () => {
    setLoading(true);
    try {
      const res = await api.evaluateEligibility(selectedEligibilityScheme, profileForm, lang);
      setEligibilityResult(res);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-col min-h-screen bg-slate-50 text-slate-900">
      {/* Header Banner */}
      <header className="bg-gradient-to-r from-blue-900 via-indigo-950 to-slate-900 text-white shadow-lg border-b border-blue-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-4 flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <div className="w-12 h-12 bg-amber-500 rounded-full flex items-center justify-center font-bold text-blue-950 text-xl shadow-md border-2 border-white">
              🏛️
            </div>
            <div>
              <h1 className="text-xl sm:text-2xl font-bold tracking-tight">{t.appTitle}</h1>
              <p className="text-xs sm:text-sm text-blue-200">{t.subTitle}</p>
            </div>
          </div>

          {/* Language Switcher */}
          <div className="flex items-center space-x-2 bg-blue-950/70 p-1.5 rounded-lg border border-blue-700">
            <span className="text-xs text-blue-300 font-medium px-2">Language:</span>
            {(['ta', 'en', 'hi'] as const).map(l => (
              <button
                key={l}
                onClick={() => setLang(l)}
                className={`px-3 py-1 rounded text-xs font-semibold transition ${lang === l ? 'bg-amber-500 text-slate-950 shadow' : 'text-blue-200 hover:bg-blue-800'}`}
              >
                {l === 'ta' ? 'தமிழ்' : l === 'en' ? 'English' : 'हिंदी'}
              </button>
            ))}
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="max-w-7xl mx-auto px-4 sm:px-6 flex space-x-2 overflow-x-auto text-sm font-medium border-t border-blue-800/60 pt-2 pb-1">
          {[
            { id: 'chat', label: t.navChat, icon: '💬' },
            { id: 'schemes', label: t.navSchemes, icon: '📑' },
            { id: 'eligibility', label: t.navEligibility, icon: '⚖️' },
            { id: 'documents', label: t.navDocs, icon: '📜' },
            { id: 'contradictions', label: t.navContradictions, icon: '⚠️' },
            { id: 'admin', label: t.navAdmin, icon: '📊' },
          ].map(tab => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id as any)}
              className={`px-3 py-2 rounded-t-lg transition flex items-center space-x-1.5 ${activeTab === tab.id ? 'bg-slate-50 text-blue-950 font-bold' : 'text-blue-200 hover:bg-blue-800/40'}`}
            >
              <span>{tab.icon}</span>
              <span>{tab.label}</span>
            </button>
          ))}
        </nav>
      </header>

      {/* Main Content Body */}
      <main className="flex-1 max-w-7xl w-full mx-auto p-4 sm:p-6">
        {activeTab === 'chat' && (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="lg:col-span-2 flex flex-col bg-white rounded-xl shadow border border-slate-200 h-[720px]">
              <div className="p-3 bg-slate-100 border-b border-slate-200 flex items-center justify-between gap-2 text-xs">
                <span className="font-semibold text-slate-700">🎯 Focused Scheme:</span>
                <select
                  value={selectedSchemeFilter}
                  onChange={(e) => setSelectedSchemeFilter(e.target.value)}
                  className="bg-white border border-slate-300 rounded px-2.5 py-1 text-xs"
                >
                  <option value="">All Government Schemes (Global Search)</option>
                  {schemes.map(s => (
                    <option key={s.code} value={s.code}>{lang === 'ta' ? s.title_ta : s.title_en}</option>
                  ))}
                </select>
              </div>

              <div className="flex-1 overflow-y-auto p-4 space-y-4">
                {messages.map((m, idx) => (
                  <div key={idx} className={`flex flex-col ${m.sender === 'user' ? 'items-end' : 'items-start'}`}>
                    <div className="flex items-center space-x-1 text-xs text-slate-500 mb-1">
                      <span className="font-bold">{m.sender === 'user' ? 'Citizen' : 'Verified AI Assistant'}</span>
                      <span>•</span>
                      <span className="uppercase">{m.language}</span>
                    </div>

                    {m.is_abstained ? (
                      <div className="max-w-xl bg-amber-50 border-2 border-amber-400 p-4 rounded-xl text-amber-900">
                        <div className="flex items-center space-x-2 font-bold mb-1">
                          <span>🛡️</span>
                          <span>{t.abstentionNotice}</span>
                        </div>
                        <p className="text-sm">{m.content}</p>
                        {m.abstention_reason && (
                          <div className="text-xs bg-amber-100 p-2 rounded mt-2">
                            <b>Reason:</b> {m.abstention_reason}
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className={`max-w-2xl p-4 rounded-2xl text-sm leading-relaxed ${m.sender === 'user' ? 'bg-blue-600 text-white rounded-br-none' : 'bg-slate-50 text-slate-800 border border-slate-200 rounded-bl-none'}`}>
                        <div className="whitespace-pre-line">{m.content}</div>

                        {/* Verified Claims */}
                        {m.verified_claims && m.verified_claims.length > 0 && (
                          <div className="mt-3 pt-3 border-t border-slate-200">
                            <p className="text-xs font-bold text-slate-700 uppercase mb-2">🔍 {t.claimsTitle}</p>
                            <div className="space-y-2">
                              {m.verified_claims.map((claim, cIdx) => (
                                <div key={cIdx} className="p-2 bg-white rounded border border-slate-200 text-xs">
                                  <div className="flex justify-between items-center">
                                    <span className="font-medium text-slate-800">{claim.claim_text}</span>
                                    <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                      claim.status === 'supported' ? 'bg-green-100 text-green-800' :
                                      claim.status === 'partially_supported' ? 'bg-yellow-100 text-yellow-800' :
                                      claim.status === 'contradicted' ? 'bg-red-100 text-red-800' : 'bg-slate-200 text-slate-700'
                                    }`}>
                                      {claim.status.toUpperCase()} ({(claim.confidence * 100).toFixed(0)}%)
                                    </span>
                                  </div>
                                  {claim.source_doc_number && (
                                    <div className="text-[11px] text-slate-500 mt-1">
                                      📄 {claim.source_doc_number} (Pg {claim.source_page})
                                    </div>
                                  )}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Citations */}
                        {m.citations && m.citations.length > 0 && (
                          <div className="mt-3 pt-2 text-xs border-t border-slate-200">
                            <p className="font-bold text-slate-700 mb-1">📌 {t.citationsTitle}:</p>
                            <div className="flex flex-wrap gap-1.5">
                              {m.citations.map((c, citIdx) => (
                                <span key={citIdx} className="bg-blue-50 text-blue-900 border border-blue-200 px-2 py-1 rounded text-[11px]">
                                  📜 {c.doc_number} (Pg {c.page_number})
                                </span>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))}
                {loading && <div className="text-xs text-slate-500">Retrieving official G.O.s and validating factual claims...</div>}
              </div>

              {/* Sample Prompts */}
              <div className="px-4 py-2 bg-slate-50 border-t border-slate-200 flex flex-wrap gap-1.5">
                {[t.samplePrompt1, t.samplePrompt2, t.samplePrompt3].map((prompt, pIdx) => (
                  <button
                    key={pIdx}
                    onClick={() => handleSendMessage(prompt)}
                    className="text-xs bg-white text-slate-700 border border-slate-300 rounded-full px-3 py-1 hover:bg-blue-50 transition"
                  >
                    💡 {prompt}
                  </button>
                ))}
              </div>

              {/* Input Bar */}
              <div className="p-3 bg-white border-t border-slate-200 flex gap-2">
                <input
                  type="text"
                  value={inputQuery}
                  onChange={(e) => setInputQuery(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && handleSendMessage()}
                  placeholder={t.inputPlaceholder}
                  className="flex-1 border border-slate-300 rounded-xl px-4 py-2 text-sm focus:ring-2 focus:ring-blue-600 focus:outline-none"
                />
                <button
                  onClick={() => handleSendMessage()}
                  disabled={loading || !inputQuery.trim()}
                  className="bg-blue-600 hover:bg-blue-700 disabled:bg-slate-300 text-white font-semibold px-5 py-2 rounded-xl text-sm transition"
                >
                  {t.sendBtn}
                </button>
              </div>
            </div>

            {/* Right Pane */}
            <div className="space-y-4">
              <div className="bg-white p-4 rounded-xl shadow border border-slate-200">
                <h3 className="font-bold text-slate-800 text-sm mb-2">🛡️ Research Contributions</h3>
                <div className="space-y-2 text-xs text-slate-600">
                  <div className="p-2 bg-blue-50 rounded border border-blue-100">
                    <b className="text-blue-900 block">1. Claim-Level NLI Verification</b>
                    Decomposes answers into atomic facts and checks against source passages.
                  </div>
                  <div className="p-2 bg-emerald-50 rounded border border-emerald-100">
                    <b className="text-emerald-900 block">2. Deterministic Rule Reasoner</b>
                    Evaluates applicant criteria via 3-valued predicate logic.
                  </div>
                  <div className="p-2 bg-amber-50 rounded border border-amber-100">
                    <b className="text-amber-900 block">3. Version Graph & Contradictions</b>
                    Tracks G.O. amendments and resolves conflicting clauses by effective date.
                  </div>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Tab 2: Schemes */}
        {activeTab === 'schemes' && (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
            {schemes.map(s => (
              <div key={s.id} className="bg-white rounded-xl shadow border border-slate-200 p-5 flex flex-col justify-between">
                <div>
                  <div className="flex justify-between items-center mb-2">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100">{s.jurisdiction}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-100 text-blue-800">{s.category}</span>
                  </div>
                  <h3 className="font-bold text-slate-900 text-base mb-1">{lang === 'ta' ? s.title_ta : s.title_en}</h3>
                  <p className="text-xs text-slate-500 mb-2">{s.department}</p>
                  <p className="text-xs text-slate-600 line-clamp-3 mb-3">{lang === 'ta' ? s.description_ta : s.description_en}</p>
                </div>
                <div className="pt-3 border-t border-slate-100 flex justify-between text-xs">
                  <a href={s.official_portal_url} target="_blank" rel="noreferrer" className="text-blue-600 font-semibold hover:underline">Portal ↗</a>
                  <button onClick={() => { setSelectedEligibilityScheme(s.code); setActiveTab('eligibility'); }} className="bg-blue-600 text-white px-3 py-1.5 rounded">Check Eligibility</button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Tab 3: Eligibility */}
        {activeTab === 'eligibility' && (
          <div className="max-w-4xl mx-auto space-y-6">
            <div className="bg-white p-6 rounded-xl shadow border border-slate-200">
              <h2 className="text-xl font-bold text-slate-800 mb-4">{t.eligibilityTitle}</h2>
              <div className="space-y-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase mb-1">Target Scheme</label>
                  <select
                    value={selectedEligibilityScheme}
                    onChange={(e) => setSelectedEligibilityScheme(e.target.value)}
                    className="w-full bg-slate-50 border border-slate-300 rounded-lg px-3 py-2 text-sm"
                  >
                    {schemes.map(s => (
                      <option key={s.code} value={s.code}>{lang === 'ta' ? s.title_ta : s.title_en}</option>
                    ))}
                  </select>
                </div>

                <button
                  onClick={handleEvaluateEligibility}
                  disabled={loading}
                  className="w-full bg-blue-600 hover:bg-blue-700 text-white font-bold py-2.5 rounded-lg text-sm transition"
                >
                  {loading ? "Evaluating..." : "Run Transparent Eligibility Screening"}
                </button>
              </div>
            </div>

            {eligibilityResult && (
              <div className="bg-white p-6 rounded-xl shadow border border-slate-200 space-y-4">
                <div className="flex justify-between items-center border-b pb-3">
                  <h3 className="text-lg font-bold text-slate-800">{eligibilityResult.scheme_title}</h3>
                  <span className={`px-4 py-1 rounded-full text-xs font-extrabold uppercase ${
                    eligibilityResult.verdict === 'ELIGIBLE' ? 'bg-emerald-100 text-emerald-800 border border-emerald-300' :
                    eligibilityResult.verdict === 'INELIGIBLE' ? 'bg-rose-100 text-rose-800 border border-rose-300' :
                    'bg-amber-100 text-amber-800 border border-amber-300'
                  }`}>
                    {eligibilityResult.verdict}
                  </span>
                </div>
                <p className="text-sm text-slate-700 bg-slate-50 p-3 rounded">{eligibilityResult.summary_explanation}</p>
                <div className="divide-y border rounded-lg overflow-hidden">
                  {eligibilityResult.conditions.map((cond, idx) => (
                    <div key={idx} className="p-3 bg-white flex justify-between items-center text-xs">
                      <div>
                        <span className="font-bold text-slate-800">{cond.rule_name}</span>
                        <p className="text-slate-600">{cond.explanation}</p>
                        {cond.source_doc_no && <p className="text-[11px] text-slate-400">Source: {cond.source_doc_no} (Pg {cond.source_page})</p>}
                      </div>
                      <span className={`px-2.5 py-1 rounded font-bold ${cond.status === 'SATISFIED' ? 'bg-green-100 text-green-800' : cond.status === 'UNSATISFIED' ? 'bg-red-100 text-red-800' : 'bg-slate-200 text-slate-700'}`}>
                        {cond.status}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Tab 4: Documents */}
        {activeTab === 'documents' && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {documents.map((doc, idx) => (
              <div key={idx} className="bg-white rounded-xl shadow border border-slate-200 p-5 flex flex-col justify-between">
                <div>
                  <div className="flex justify-between mb-2">
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100">v{doc.version}</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-blue-100 text-blue-800">{doc.status}</span>
                  </div>
                  <h3 className="font-bold text-slate-900 text-sm mb-1">{doc.title}</h3>
                  <p className="text-xs text-blue-900 font-semibold mb-2">{doc.document_number}</p>
                  <p className="text-xs text-slate-500 mb-2">{doc.authority_issuer}</p>
                  <div className="text-[11px] bg-slate-50 p-2 rounded border mb-3">
                    <div>Effective: <b>{doc.effective_date}</b> | Pages: <b>{doc.total_pages}</b></div>
                  </div>
                </div>
                <div className="pt-3 border-t flex justify-between text-xs">
                  <a href={doc.source_url} target="_blank" rel="noreferrer" className="text-blue-600 font-semibold hover:underline">Gazette ↗</a>
                  <a href={`/api/v1/documents/${doc.id}/pdf`} target="_blank" rel="noreferrer" className="bg-slate-800 text-white px-3 py-1.5 rounded">View PDF</a>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Tab 5: Contradictions */}
        {activeTab === 'contradictions' && (
          <div className="space-y-4">
            {contradictions.map((c, idx) => (
              <div key={idx} className="bg-white rounded-xl shadow border border-slate-200 p-5 space-y-3">
                <div className="flex justify-between border-b pb-2">
                  <h3 className="font-bold text-slate-800 text-sm">{c.topic} ({c.scheme_title})</h3>
                  <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-blue-100 text-blue-800">{c.resolution_status}</span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                  <div className="p-3 bg-emerald-50 rounded border border-emerald-200">
                    <b className="text-emerald-900">Active Order: {c.primary_doc_number} (Pg {c.primary_page})</b>
                    <p className="mt-1 font-mono">"{c.primary_passage}"</p>
                  </div>
                  <div className="p-3 bg-rose-50 rounded border border-rose-200">
                    <b className="text-rose-900">Superseded Order: {c.conflicting_doc_number} (Pg {c.conflicting_page})</b>
                    <p className="mt-1 font-mono">"{c.conflicting_passage}"</p>
                  </div>
                </div>
                <div className="p-2.5 bg-slate-50 rounded text-xs text-slate-700">
                  <b>Resolution:</b> {c.resolution_explanation}
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Tab 6: Admin */}
        {activeTab === 'admin' && adminStats && (
          <div className="space-y-6">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              <div className="bg-white p-4 rounded-xl shadow border">
                <span className="text-xs text-slate-500 font-medium">Pilot Schemes</span>
                <p className="text-2xl font-extrabold text-blue-900 mt-1">{adminStats.knowledge_base.total_schemes}</p>
              </div>
              <div className="bg-white p-4 rounded-xl shadow border">
                <span className="text-xs text-slate-500 font-medium">Government G.O.s</span>
                <p className="text-2xl font-extrabold text-blue-900 mt-1">{adminStats.knowledge_base.total_documents}</p>
              </div>
              <div className="bg-white p-4 rounded-xl shadow border">
                <span className="text-xs text-slate-500 font-medium">Vector Chunks</span>
                <p className="text-2xl font-extrabold text-blue-900 mt-1">{adminStats.knowledge_base.total_indexed_chunks}</p>
              </div>
              <div className="bg-white p-4 rounded-xl shadow border">
                <span className="text-xs text-slate-500 font-medium">Structured Rules</span>
                <p className="text-2xl font-extrabold text-blue-900 mt-1">{adminStats.knowledge_base.total_structured_rules}</p>
              </div>
            </div>

            <div className="bg-white p-6 rounded-xl shadow border">
              <h3 className="font-bold text-slate-800 text-sm mb-3">Claim Verification Pipeline Stats</h3>
              <div className="grid grid-cols-3 gap-4 text-center">
                <div className="p-4 bg-emerald-50 rounded border border-emerald-200">
                  <span className="text-xs font-bold text-emerald-800">SUPPORTED</span>
                  <p className="text-2xl font-bold text-emerald-900">{adminStats.system_activity.claims_breakdown.supported}</p>
                </div>
                <div className="p-4 bg-rose-50 rounded border border-rose-200">
                  <span className="text-xs font-bold text-rose-800">CONTRADICTED</span>
                  <p className="text-2xl font-bold text-rose-900">{adminStats.system_activity.claims_breakdown.contradicted}</p>
                </div>
                <div className="p-4 bg-slate-100 rounded border">
                  <span className="text-xs font-bold text-slate-700">UNSUPPORTED</span>
                  <p className="text-2xl font-bold text-slate-800">{adminStats.system_activity.claims_breakdown.unsupported}</p>
                </div>
              </div>
            </div>
          </div>
        )}
      </main>

      {/* Footer */}
      <footer className="bg-slate-900 text-slate-400 text-xs border-t border-slate-800 py-4 mt-8">
        <div className="max-w-7xl mx-auto px-4 flex flex-col sm:flex-row items-center justify-between gap-2">
          <p>© 2026 Evidence-Grounded Multilingual AI Assistant. Final Year Engineering Project.</p>
          <p className="text-slate-500">Built with React, TypeScript, Tailwind CSS, FastAPI, and ChromaDB.</p>
        </div>
      </footer>
    </div>
  );
}
