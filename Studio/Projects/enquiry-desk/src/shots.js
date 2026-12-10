// The one take for "Booked While You Work": [t, target (Vector3 | subject), dist, az, el, fov, target offset?, {ease}?] and impact shakes [t, amp, decay].
// az 0 = camera on the +z side looking toward −z (cards read upright); el in radians. Vertical frame: horizontal view ≈ 0.37 × dist, vertical ≈ 0.65 × dist.
import { T, DUR } from './film.js';
const R = { ease: 1 };
export const KEYS = [
  // 1 hook: the question on the tent beside the customer's phone; a slow macro glide
  [0.0, 'hook', 1.38, -.04, .5, 34],
  [3.3, 'hook', 1.26, -.24, .6, 34, null, R],
  // 2 rise over the form to read it; the Send press
  [3.8, 'cust', 1.08, .05, 1.0, 34],
  [4.6, 'cust', 1.05, .02, 1.05, 34, null, R],
  // 3 drop low for the pop; whip right with the hops to the CRM
  [5.0, 'job', .72, .14, .58, 34],
  [5.45, 'job', .72, .16, .58, 34, null, R],
  [6.0, 'job', .85, -.1, .72, 35],
  // 4 the CRM card: the lead, the stamp
  [6.45, 'crm', 1.36, -.05, .96, 35],
  [9.45, 'crm', 1.32, -.02, 1.02, 35, null, R],
  // 5 ride the leap to the assistant; read the offer; pull up to see the envelope's round trip; back in for the reply
  [9.72, 'job', .98, .04, .74, 35],
  [10.3, 'ai', 1.42, .05, .96, 35],
  [10.75, 'ai', 1.4, .03, 1.0, 35, null, R],
  [11.2, 'aiWide', 2.3, .08, 1.06, 35],
  [11.9, 'aiWide', 2.26, .06, 1.08, 35, null, R],
  [12.4, 'ai2', 1.42, .02, 1.0, 35],
  // 6 the hold on the consent
  [14.95, 'ai2', 1.36, .0, 1.04, 35, null, R],
  // 7 signature: ride the job to the diary; the reverse pop into Fri 10am
  [15.4, 'job', .85, -.1, .72, 35],
  [15.85, 'slot', .9, -.05, .9, 35],
  [17.8, 'diary', 1.5, -.02, .98, 35, null, R],
  // 8 the bell to the owner's phone; the banner
  [18.35, 'bell', 1.0, .08, .74, 35],
  [18.7, 'owner', 1.04, .04, .98, 35],
  [20.0, 'owner', 1.0, .02, 1.02, 35, null, R],
  [20.75, 'owner', 1.9, .03, 1.1, 35],   // rise straight up over the phone first, so it shrinks in place rather than sliding under the label
  // 9 curtain call: one long rise and pull-back over the whole desk, the title card at the front
  [21.7, 'final', 3.85, .04, .98, 36],
  [DUR, 'final', 3.9, .08, 1.0, 36],
];
export const SHAKES = [[T.send, .0015, 10], [T.click, .004, 9], [T.titleLand, .003, 9]];
