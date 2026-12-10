// node --test tests/booking-flow.test.ts  (Node 22 strips the types)
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runFlow, fill, HAPPY_PATH, REJECTION, EXPIRED_SLOT, FAILED_SAVE } from '../remotion/src/pilot/booking.ts';

test('happy path saves, then notifies both sides, in order', () => {
  const r = runFlow(HAPPY_PATH);
  assert.equal(r.status, 'Booked');
  assert.ok(r.booked && r.customerConfirmed && r.ownerNotified);
  const i = (s: string) => r.steps.indexOf(s as never);
  assert.ok(i('customer_accepted') < i('availability_rechecked'));
  assert.ok(i('availability_rechecked') < i('booking_saved'));
  assert.ok(i('booking_saved') < i('customer_notified'));
});

for (const sc of [REJECTION, EXPIRED_SLOT, FAILED_SAVE]) {
  test(`${sc.name} can never show Booked or a confirmation`, () => {
    const r = runFlow(sc);
    assert.notEqual(r.status, 'Booked');
    assert.equal(r.booked, false);
    assert.equal(r.customerConfirmed, false);
    assert.equal(r.ownerNotified, false);
    assert.ok(!r.steps.includes('booking_saved'));
  });
}

test('a quote request is never a booking: no booked status before consent', () => {
  const r = runFlow({ name: 'no-consent', customerAccepts: false, slotStillFree: true, saveSucceeds: true });
  assert.ok(!r.steps.includes('booking_saved'));
});

test('all reel copy fills from the single story fixture', () => {
  const fx = JSON.parse(readFileSync(new URL('../Studio/Projects/from-enquiry-to-booked/fixtures/story.json', import.meta.url), 'utf8'));
  const vars = { customer: fx.customer.name, day: fx.slot.day, time: fx.slot.time, timeShort: fx.slot.timeShort, price: fx.service.pricePounds };
  for (const [k, v] of Object.entries(fx.copy)) assert.ok(!fill(v as string, vars).includes('{'), k);
  assert.equal(fill(fx.copy.assistantOffer, vars), 'Hi Alex, Friday at 10am is free for £25. Shall I book you in?');
  assert.throws(() => fill('{missing}', vars));
});
