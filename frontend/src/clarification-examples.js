const examples = [
  [/\blow[- ]stock\b|\bhow many items\b|\bthreshold\b/i, 'Warn staff when only 5 items are left.'],
  [/\bnegative stock\b|\bbelow zero\b/i, 'Stop staff from taking out more items than are in stock.'],
  [/\bwho\b.*\bapprov|\bautomatically\b.*\bconfirm|\bconfirm\w*\b.*\bautomatically\b|\bapprov\w*\b.*\bbook/i, 'Only staff can approve a booking.'],
  [/\bwho\b.*\bcancel/i, 'Customers can cancel their own bookings.'],
  [/\bcancel\w*\b|\breschedul\w*\b/i, 'Customers can make changes up to 24 hours before the appointment.'],
  [/\bdouble[- ]book\w*\b|\bsame slot\b|\boverlap\w*\b/i, 'If a time slot is already booked, offer the next free slot.'],
  [/\bhow (?:long|fast|soon)\b|\bquickly\b/i, 'Show the update within 10 seconds.'],
  [/\bsku\b|\bbarcode\b/i, 'Each product needs its own unique SKU.'],
  [/\blanguages?\b/i, 'English is enough for the first version.'],
  [/\bwho\b|\bpermission\w*\b|\baccess\b/i, 'Only staff can make changes. Other users can view them.'],
]

export function clarificationExample(question, kind) {
  return examples.find(([pattern]) => pattern.test(question))?.[1]
    ?? (kind === 'inventory'
      ? 'For each stock change, record the quantity, date, and reason.'
      : 'Show the appointment date, time, and booking status.')
}
