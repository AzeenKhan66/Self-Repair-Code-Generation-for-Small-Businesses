const indicators = {
  booking: [
    /\b(?:bookings?|appointments?|reservations?)\b/i,
    /\b(?:time slots?|book (?:a|an|the|rooms?|tables?|tickets?)|reschedul\w*)\b/i,
    /\b(?:clinic|salon|hotel|patients?)\b/i,
    /\b(?:availability|schedule|calendar)\b/i,
  ],
  inventory: [
    /\b(?:inventory|stockroom|warehouse)\b/i,
    /\b(?:skus?|stock levels?|stock movements?|low stock|out of stock)\b/i,
    /\b(?:products?|suppliers?|stock|quantities|quantity)\b/i,
    /\b(?:receipts?|reorder|adjustments?|barcodes?)\b/i,
  ],
}
const weights = [4, 3, 2, 1]

export function detectApplicationType(brief) {
  const score = kind => indicators[kind].reduce((total, pattern, index) =>
    total + (pattern.test(brief) ? weights[index] : 0), 0)
  const booking = score('booking')
  const inventory = score('inventory')
  if (Math.abs(booking - inventory) < 2) return null
  return booking > inventory ? 'booking' : 'inventory'
}
