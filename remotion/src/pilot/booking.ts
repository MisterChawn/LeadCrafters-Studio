// Booking workflow model for the pilot "From Enquiry to Booked".
// enquiry → CRM record → AI contact → slot offered → customer accepts → availability rechecked → booking saved → notified
// The reel's on-screen statuses are derived from runFlow(); "Booked" and the confirmations exist only after a successful save.
// Everything here is illustrative: no messages are sent, no calendars written, no CRM called.

export type Step =
  | 'enquiry_received'
  | 'crm_record_created'
  | 'ai_contacting'
  | 'slot_offered'
  | 'customer_accepted'
  | 'customer_declined'
  | 'availability_rechecked'
  | 'slot_expired'
  | 'booking_saved'
  | 'save_failed'
  | 'customer_notified'
  | 'owner_notified';

export type CrmStatus = 'New lead' | 'AI team contacting' | 'Awaiting reply' | 'Booked' | 'Needs attention' | 'Closed';

export interface Scenario {
  name: string;
  customerAccepts: boolean;
  slotStillFree: boolean;
  saveSucceeds: boolean;
}

export interface FlowResult {
  steps: Step[];
  status: CrmStatus;
  booked: boolean;
  customerConfirmed: boolean;
  ownerNotified: boolean;
}

export const HAPPY_PATH: Scenario = { name: 'happy', customerAccepts: true, slotStillFree: true, saveSucceeds: true };
export const REJECTION: Scenario = { name: 'rejection', customerAccepts: false, slotStillFree: true, saveSucceeds: true };
export const EXPIRED_SLOT: Scenario = { name: 'expired-slot', customerAccepts: true, slotStillFree: false, saveSucceeds: true };
export const FAILED_SAVE: Scenario = { name: 'failed-save', customerAccepts: true, slotStillFree: true, saveSucceeds: false };

export function runFlow(s: Scenario): FlowResult {
  const steps: Step[] = ['enquiry_received', 'crm_record_created', 'ai_contacting', 'slot_offered'];
  const fail = (status: CrmStatus): FlowResult => ({ steps, status, booked: false, customerConfirmed: false, ownerNotified: false });
  if (!s.customerAccepts) { steps.push('customer_declined'); return fail('Closed'); }
  steps.push('customer_accepted');
  // consent alone is not a booking: the slot is checked again before anything is saved
  if (!s.slotStillFree) { steps.push('slot_expired'); return fail('Needs attention'); }
  steps.push('availability_rechecked');
  if (!s.saveSucceeds) { steps.push('save_failed'); return fail('Needs attention'); }
  steps.push('booking_saved', 'customer_notified', 'owner_notified');
  return { steps, status: 'Booked', booked: true, customerConfirmed: true, ownerNotified: true };
}

// Fill {placeholders} in copy from the story fixture: one source of truth for names, times and prices.
export function fill(template: string, vars: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_, k) => {
    if (!(k in vars)) throw new Error(`copy placeholder {${k}} has no value in the fixture`);
    return String(vars[k]);
  });
}
