"use client";

import { useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import {
  AlertTriangle,
  Brain,
  Droplet,
  HeartPulse,
  Loader2,
  PhoneCall,
  Pill,
  ShieldAlert,
  Stethoscope,
  X,
} from "lucide-react";
import { apiGet, apiPost } from "@/lib/api";
import { FamilyMember } from "@/lib/auth";
import { GroundedAnswer, GroundedRAGPayload } from "@/components/rag/GroundedAnswer";

interface Props {
  open: boolean;
  onClose: () => void;
  members: FamilyMember[];
  isDemo?: boolean;
  initialIncident?: string;
}

interface ICECardPayload {
  member_id: string;
  member_name: string;
  age: number;
  gender: string;
  blood_group: string;
  city: string;
  state: string;
  conditions: string[];
  allergies: string[];
  critical_medications: string[];
  anticoagulant_bleeding_alert: boolean;
  tpa_policy_id: string;
  emergency_contacts: Array<{ name: string; role: string; phone: string }>;
  memory_impairment_banner?: string | null;
  safe_return_qr_text: string;
}

const INCIDENT_PRESETS = [
  { id: "elder_fall", label: "Elder Fall / Head Impact", symptoms: "Elderly fall on floor — possible head impact, hip pain, check blood-thinner bleeding protocol" },
  { id: "chest_pain", label: "Chest Pain / Cardiac", symptoms: "Sudden chest discomfort, shortness of breath, sweating — cardiac Golden Hour steps" },
  { id: "hypoglycemia", label: "Low Blood Sugar", symptoms: "Diabetic shakiness, sweating, confusion — acute hypoglycemia first aid" },
  { id: "child_allergy", label: "Child Allergic Reaction", symptoms: "Child ingested peanut allergen — hives, wheezing, anaphylaxis steps" },
];

export function EmergencyICEModal({ open, onClose, members, isDemo = true, initialIncident }: Props) {
  const defaultMemberId =
    members[0]?.id || (isDemo ? "grandparent_savitri" : "member_1");
  const [selectedMemberId, setSelectedMemberId] = useState<string>(defaultMemberId);
  const [iceData, setIceData] = useState<ICECardPayload | null>(null);
  const [loadingIce, setLoadingIce] = useState(false);

  const [incidentType, setIncidentType] = useState(initialIncident || "elder_fall");
  const [symptoms, setSymptoms] = useState(INCIDENT_PRESETS[0].symptoms);
  const [triageLoading, setTriageLoading] = useState(false);
  const [triageRag, setTriageRag] = useState<GroundedRAGPayload | null>(null);
  const [checkedMeds, setCheckedMeds] = useState<string[]>([]);

  useEffect(() => {
    if (!open) return;
    const id = selectedMemberId || defaultMemberId;
    setLoadingIce(true);
    apiGet<ICECardPayload>(`/api/emergency/ice/${encodeURIComponent(id)}`)
      .then((res) => setIceData(res))
      .catch(() => setIceData(null))
      .finally(() => setLoadingIce(false));
  }, [open, selectedMemberId, defaultMemberId]);

  useEffect(() => {
    if (open && initialIncident) {
      const found = INCIDENT_PRESETS.find((p) => p.id === initialIncident) || INCIDENT_PRESETS[0];
      setIncidentType(found.id);
      setSymptoms(found.symptoms);
      runTriage(found.id, found.symptoms, selectedMemberId || defaultMemberId);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialIncident]);

  const runTriage = async (inc = incidentType, symp = symptoms, memId = selectedMemberId || defaultMemberId) => {
    setTriageLoading(true);
    try {
      const res = await apiPost<{
        active_medications_checked: string[];
        rag_grounding: GroundedRAGPayload;
      }>("/api/emergency/triage", {
        member_id: memId,
        incident_type: inc,
        symptoms: symp,
      });
      setCheckedMeds(res.active_medications_checked || []);
      setTriageRag(res.rag_grounding);
    } catch {
      // handled cleanly
    } finally {
      setTriageLoading(false);
    }
  };

  if (!open) return null;

  return (
    <div
      data-testid="emergency-ice-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-3 backdrop-blur-sm sm:p-5"
    >
      <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-3xl border-2 border-[#DC2626] bg-white shadow-2xl">
        {/* Urgent Red Golden Hour Header */}
        <div className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 bg-[#B91C1C] px-5 py-4 text-white">
          <div className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-white/15">
              <HeartPulse className="h-6 w-6" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-lg font-black tracking-tight">Golden Hour Emergency ICE Card</h2>
                <span className="rounded-full bg-white/20 px-2.5 py-0.5 text-[10px] font-extrabold uppercase">
                  108 / 112 Ready
                </span>
              </div>
              <p className="text-xs text-rose-100">
                Show to Ambulance / ER Doctor immediately · Cited First-Aid Triage RAG below
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {members.length > 1 && (
              <select
                value={selectedMemberId}
                onChange={(e) => setSelectedMemberId(e.target.value)}
                data-testid="ice-member-select"
                className="rounded-xl border border-white/30 bg-white/15 px-3 py-1.5 text-xs font-bold text-white outline-none"
              >
                {members.map((m) => (
                  <option key={m.id} value={m.id} className="text-slate-900">
                    {m.name} ({m.age}y)
                  </option>
                ))}
              </select>
            )}
            <button
              type="button"
              onClick={onClose}
              data-testid="ice-modal-close"
              className="rounded-xl bg-white/15 p-2 text-white hover:bg-white/25"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="space-y-5 p-5 sm:p-6">
          {loadingIce ? (
            <div className="flex items-center justify-center gap-2 py-10 text-sm font-semibold text-[#6B7280]">
              <Loader2 className="h-5 w-5 animate-spin text-[#DC2626]" />
              Loading live Emergency ICE Profile...
            </div>
          ) : iceData ? (
            <>
              {/* SmritiGuard Safe-Return Memory Impairment Banner */}
              {iceData.memory_impairment_banner && (
                <div
                  data-testid="ice-memory-impairment-banner"
                  className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-amber-400 bg-amber-50 px-4 py-3 text-amber-950"
                >
                  <div className="flex items-center gap-2.5">
                    <Brain className="h-6 w-6 shrink-0 text-amber-700" />
                    <div>
                      <div className="text-xs font-black uppercase tracking-wide text-amber-900">
                        {iceData.memory_impairment_banner}
                      </div>
                      <p className="text-xs text-amber-800">
                        Speak calmly, do not contradict, and scan the Safe-Return QR on the right to contact family.
                      </p>
                    </div>
                  </div>
                </div>
              )}

              {/* Anticoagulant Bleeding Alert */}
              {iceData.anticoagulant_bleeding_alert && (
                <div
                  data-testid="ice-anticoagulant-alert"
                  className="flex items-center gap-2.5 rounded-2xl border border-rose-300 bg-rose-50 px-4 py-3 text-xs font-bold text-[#991B1B]"
                >
                  <ShieldAlert className="h-5 w-5 shrink-0 text-[#DC2626]" />
                  ANTICOAGULANT / ANTIPLATELET ALERT: Active blood-thinner detected (e.g., Ecosprin/Aspirin) — high internal/intracranial bleed risk after head trauma or fall!
                </div>
              )}

              {/* Main ICE Grid + Safe-Return QR */}
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
                <div className="space-y-4 lg:col-span-8">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <div className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-3">
                      <div className="text-[10px] font-bold uppercase text-[#6B7280]">Patient</div>
                      <div className="mt-0.5 text-sm font-black text-[#1F2937]">{iceData.member_name}</div>
                      <div className="text-[11px] text-[#4B5563]">
                        {iceData.age}y · {iceData.gender || "—"}
                      </div>
                    </div>
                    <div className="rounded-2xl border border-rose-200 bg-rose-50 p-3">
                      <div className="flex items-center gap-1 text-[10px] font-bold uppercase text-rose-700">
                        <Droplet className="h-3 w-3" /> Blood Group
                      </div>
                      <div className="mt-0.5 text-2xl font-black text-[#B91C1C]">
                        {iceData.blood_group || "O+"}
                      </div>
                    </div>
                    <div className="col-span-2 rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-3">
                      <div className="text-[10px] font-bold uppercase text-[#6B7280]">TPA / Health Insurance ID</div>
                      <div className="mt-0.5 text-xs font-bold text-[#1F2937] break-words">
                        {iceData.tpa_policy_id}
                      </div>
                      <div className="mt-0.5 text-[11px] text-[#6B7280]">
                        Location: {iceData.city}
                        {iceData.state ? `, ${iceData.state}` : ""}
                      </div>
                    </div>
                  </div>

                  {/* Conditions, Allergies, Critical Meds */}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="rounded-2xl border border-[#ECE7DF] bg-white p-3.5">
                      <div className="flex items-center gap-1.5 text-xs font-extrabold text-[#1F2937]">
                        <Pill className="h-4 w-4 text-[#2E7D5B]" />
                        Critical Active Medications
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {iceData.critical_medications.length > 0 ? (
                          iceData.critical_medications.map((m, idx) => (
                            <span
                              key={`${m}-${idx}`}
                              className="rounded-full bg-emerald-50 px-2.5 py-0.5 text-[11px] font-bold text-[#2E7D5B]"
                            >
                              {m}
                            </span>
                          ))
                        ) : (
                          <span className="text-xs text-[#6B7280]">None logged yet</span>
                        )}
                      </div>
                    </div>

                    <div className="rounded-2xl border border-[#ECE7DF] bg-white p-3.5">
                      <div className="flex items-center gap-1.5 text-xs font-extrabold text-[#1F2937]">
                        <AlertTriangle className="h-4 w-4 text-[#D97706]" />
                        Allergies &amp; Conditions
                      </div>
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {iceData.allergies.map((a) => (
                          <span
                            key={a}
                            className="rounded-full bg-rose-100 px-2.5 py-0.5 text-[11px] font-bold text-rose-800"
                          >
                            Allergy: {a}
                          </span>
                        ))}
                        {iceData.conditions.map((c) => (
                          <span
                            key={c}
                            className="rounded-full bg-amber-100 px-2.5 py-0.5 text-[11px] font-bold text-amber-900"
                          >
                            {c}
                          </span>
                        ))}
                        {iceData.allergies.length === 0 && iceData.conditions.length === 0 && (
                          <span className="text-xs text-[#6B7280]">No known allergies/conditions</span>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Emergency Contacts */}
                  <div className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-3.5">
                    <div className="flex items-center gap-1.5 text-xs font-extrabold text-[#1F2937]">
                      <PhoneCall className="h-4 w-4 text-[#DC2626]" />
                      Emergency Contacts &amp; Family Doctor
                    </div>
                    <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                      {iceData.emergency_contacts.length > 0 ? (
                        iceData.emergency_contacts.map((c, idx) => (
                          <div
                            key={`${c.name}-${idx}`}
                            className="flex items-center justify-between rounded-xl border border-[#ECE7DF] bg-white px-3 py-2 text-xs"
                          >
                            <div>
                              <div className="font-bold text-[#1F2937]">{c.name}</div>
                              <div className="text-[10px] text-[#6B7280]">{c.role}</div>
                            </div>
                            <span className="font-mono font-bold text-[#2E7D5B]">{c.phone || "—"}</span>
                          </div>
                        ))
                      ) : (
                        <div className="text-xs text-[#6B7280]">
                          Dial 108 (Ambulance) or 112 (National Emergency) · Add contacts in Family Hub.
                        </div>
                      )}
                    </div>
                  </div>
                </div>

                {/* Safe-Return / Emergency QR Card */}
                <div className="flex flex-col items-center justify-center rounded-2xl border-2 border-dashed border-[#DC2626]/40 bg-[#FFF7F7] p-4 text-center lg:col-span-4">
                  <div className="rounded-2xl bg-white p-3 shadow-md">
                    <QRCodeSVG value={iceData.safe_return_qr_text} size={148} />
                  </div>
                  <div className="mt-3 text-xs font-black text-[#991B1B]">
                    {iceData.memory_impairment_banner
                      ? "Memory Impairment — Safe-Return QR"
                      : "Emergency Responder ICE QR"}
                  </div>
                  <p className="mt-1 text-[11px] text-[#4B5563]">
                    Offline JSON payload with blood group, allergies, city &amp; primary caregiver contact.
                  </p>
                </div>
              </div>
            </>
          ) : null}

          {/* Inline Post-Fall & Emergency First-Aid RAG Triage */}
          <div className="rounded-2xl border border-[#ECE7DF] bg-[#FAF8F5] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Stethoscope className="h-4 w-4 text-[#DC2626]" />
                <h3 className="text-sm font-extrabold text-[#1F2937]">
                  Golden Hour First-Aid RAG Triage (ICMR / Red Cross Protocols)
                </h3>
              </div>
              <span className="text-[10px] font-bold text-[#6B7280]">
                Cross-checked against active medications
              </span>
            </div>

            <div className="flex flex-wrap gap-1.5">
              {INCIDENT_PRESETS.map((p) => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setIncidentType(p.id);
                    setSymptoms(p.symptoms);
                    runTriage(p.id, p.symptoms);
                  }}
                  className={`rounded-full px-3 py-1 text-xs font-bold transition ${
                    incidentType === p.id
                      ? "bg-[#DC2626] text-white"
                      : "border border-[#DFD8CC] bg-white text-[#374151] hover:border-rose-400"
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>

            <div className="flex gap-2">
              <input
                value={symptoms}
                onChange={(e) => setSymptoms(e.target.value)}
                placeholder="Describe symptoms or fall details..."
                className="flex-1 rounded-xl border border-[#DDD5C7] bg-white px-3 py-2 text-xs text-[#1F2937] outline-none focus:border-[#DC2626]"
              />
              <button
                type="button"
                disabled={triageLoading}
                onClick={() => runTriage()}
                data-testid="ice-run-triage-btn"
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#DC2626] px-4 py-2 text-xs font-bold text-white hover:bg-[#B91C1C] disabled:opacity-50"
              >
                {triageLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <HeartPulse className="h-3.5 w-3.5" />}
                Get Cited Checklist
              </button>
            </div>

            {checkedMeds.length > 0 && (
              <div className="text-[11px] text-[#4B5563]">
                <strong>Medications cross-checked:</strong> {checkedMeds.join(", ")}
              </div>
            )}

            <GroundedAnswer
              data={triageRag}
              loading={triageLoading}
              streamingLabel="Retrieving ICMR & Red Cross First-Aid protocols..."
              title="Cited Golden Hour First-Aid Checklist"
            />
          </div>
        </div>
      </div>
    </div>
  );
}
