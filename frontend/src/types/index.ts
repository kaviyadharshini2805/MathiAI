export interface VerifiedClaim {
  claim_text: string;
  status: 'supported' | 'partially_supported' | 'contradicted' | 'unsupported';
  confidence: number;
  source_doc_number?: string;
  source_page?: number;
  evidence_excerpt?: string;
}

export interface Citation {
  document_id: string;
  doc_number: string;
  scheme_title: string;
  page_number: number;
  effective_date: string;
  source_url: string;
  excerpt: string;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'assistant';
  content: string;
  language: string;
  is_abstained?: boolean;
  abstention_reason?: string;
  verified_claims?: VerifiedClaim[];
  citations?: Citation[];
  timestamp?: string;
}

export interface Scheme {
  id: string;
  code: string;
  title_en: string;
  title_ta: string;
  title_hi?: string;
  description_en: string;
  description_ta: string;
  category: 'education' | 'agriculture' | 'healthcare';
  jurisdiction: 'Tamil Nadu' | 'Central';
  department: string;
  official_portal_url: string;
  benefit_summary_en: string;
  benefit_summary_ta: string;
  application_mode: string;
  is_active: boolean;
}

export interface ConditionResult {
  rule_name: string;
  attribute_name: string;
  status: 'SATISFIED' | 'UNSATISFIED' | 'UNKNOWN';
  user_value: any;
  required_condition: string;
  explanation: string;
  source_doc_no?: string;
  source_page?: number;
  clause_ref?: string;
  is_mandatory: boolean;
}

export interface EligibilityResponse {
  scheme_code: string;
  scheme_title: string;
  verdict: 'ELIGIBLE' | 'POTENTIALLY_ELIGIBLE' | 'INELIGIBLE' | 'INSUFFICIENT_INFORMATION';
  conditions: ConditionResult[];
  summary_explanation: string;
  disclaimer: string;
}

export interface ContradictionItem {
  id: string;
  scheme_code: string;
  scheme_title: string;
  topic: string;
  primary_doc_number: string;
  primary_page: number;
  primary_passage: string;
  conflicting_doc_number: string;
  conflicting_page: number;
  conflicting_passage: string;
  resolution_status: string;
  resolution_explanation?: string;
}

export interface DocumentItem {
  id: string;
  title: string;
  document_number: string;
  version: string;
  publication_date: string;
  effective_date: string;
  status: string;
  source_url: string;
  authority_issuer: string;
  total_pages: number;
}
