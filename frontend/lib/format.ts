const formatters = new Map<string, Intl.NumberFormat>();

function formatterFor(currency: string): Intl.NumberFormat {
  let formatter = formatters.get(currency);
  if (!formatter) {
    try {
      formatter = new Intl.NumberFormat("en-US", { style: "currency", currency });
    } catch {
      // Intl throws on a currency code it doesn't recognize — fall back
      // rather than let a bad/unknown code break the whole page.
      formatter = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
    }
    formatters.set(currency, formatter);
  }
  return formatter;
}

export function formatCurrency(value: string | number, currency = "USD"): string {
  return formatterFor(currency).format(Number(value));
}

export function formatDate(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}
