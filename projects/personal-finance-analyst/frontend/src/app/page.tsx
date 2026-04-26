import { SummaryCard } from "../components/summary-card";

const cards = [
  { title: "Net Worth", value: "$0.00", note: "Awaiting asset/liability confirmations" },
  { title: "Monthly Income", value: "$6,068.66", note: "Based on seeded W-2" },
  { title: "Monthly Expenses", value: "$4,926.73", note: "Rental + medical seeded expenses" },
  { title: "Crypto Unknown Basis", value: "$2,993.63", note: "Cleanup required" },
];

const alerts = [
  "Confirm filing status and dependents for tax calculations.",
  "Upload full Coinbase and wallet transaction history.",
  "Provide rental income, property value, and mortgage principal balance.",
];

export default function HomePage() {
  return (
    <main className="min-h-screen bg-slate-950 text-slate-100 p-8">
      <section className="max-w-6xl mx-auto space-y-8">
        <header>
          <h1 className="text-3xl font-bold">AI Financial Command Center</h1>
          <p className="text-slate-400 mt-2">
            Secure, auditable personal finance intelligence for taxes, crypto, rental, and business planning.
          </p>
        </header>

        <section className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-4 gap-4">
          {cards.map((card) => (
            <SummaryCard key={card.title} title={card.title} value={card.value} note={card.note} />
          ))}
        </section>

        <section className="bg-slate-900 border border-slate-800 rounded-xl p-6">
          <h2 className="text-xl font-semibold">Required Confirmations</h2>
          <ul className="mt-4 list-disc list-inside space-y-2 text-slate-300">
            {alerts.map((alert) => (
              <li key={alert}>{alert}</li>
            ))}
          </ul>
        </section>
      </section>
    </main>
  );
}
