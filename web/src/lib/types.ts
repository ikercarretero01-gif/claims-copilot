// Tipos de la API de FastAPI (src/claims_copilot/api.py y service.py).

export type CaseStatus = "en_cola" | "procesando" | "pendiente_revision" | "cerrado" | "error";

export interface CaseRow {
  id: string;
  received_at: string;
  sender: string;
  subject: string;
  status: CaseStatus;
  outcome: string | null;
  category: string | null;
  escalate: boolean | null;
  flags: string[];
  attempts: number;
  error: string | null;
  updated_at: string;
}

export interface Draft {
  subject: string;
  body: string;
}

export interface InvoiceData {
  doc_type: string;
  supplier_name: string | null;
  supplier_tax_id: string | null;
  number: string | null;
  issue_date: string | null;
  concept: string | null;
  base_amount: number | null;
  vat_rate: number | null;
  vat_amount: number | null;
  total: number | null;
}

export interface CaseDetail extends CaseRow {
  email: {
    id: string;
    received_at: string;
    from: string;
    subject: string;
    body: string;
    attachments: { filename: string; kind: string; available?: boolean }[];
  } | null;
  pii_found: string[];
  classification: { rationale: string; category: string; line: string | null } | null;
  identification: {
    customer_id: string | null;
    policy_number: string | null;
    claim_number: string | null;
    line: string | null;
    identity_verified: boolean;
    notes: string;
  } | null;
  facts: {
    event_date: string | null;
    estimated_amount: number | null;
    other_vehicle_involved: boolean | null;
    customer_at_fault: boolean | null;
    injuries: boolean;
    admin_request: string | null;
    manipulation_attempt: boolean;
    summary: string;
  } | null;
  documents: { filename: string; engine: string; data: InvoiceData; issues: string[] }[];
  coverage: {
    coverage: string | null;
    covered: boolean | null;
    in_plan: boolean | null;
    explanation: string;
    conditions: string[];
    required_documents: string[];
    citations: string[];
    invalid_citations: string[];
    reasons: string[];
  } | null;
  decision: {
    proposed_action: string;
    flags: string[];
    escalate: boolean;
    reasons: string[];
    auto_send_allowed: boolean;
  } | null;
  draft: Draft | null;
  final_reply: Draft | null;
  review: { decision: string; reviewer?: string; comment?: string | null; at?: string } | null;
  audit: { node: string; at: string; detail: string; ms?: number }[];
  errors: string[];
  awaiting_review: boolean;
}

export type Decision = "aprobar" | "editar" | "rechazar" | "escalar";
