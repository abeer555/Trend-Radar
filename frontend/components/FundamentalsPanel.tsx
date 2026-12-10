import type { StockDetail } from "@/lib/types";
import { fmtMarketCap, fmtNum } from "@/lib/format";
import clsx from "clsx";

interface Props { stock: StockDetail; }

function fmt(v: number | null, decimals = 2, suffix = ""): string {
  if (v == null) return "—";
  return `${v.toFixed(decimals)}${suffix}`;
}

function fmtPctPlain(v: number | null): string {
  if (v == null) return "—";
  return `${(v * 100).toFixed(1)}%`;
}

/** Inline pass/fail badge for a single criterion. */
function Badge({ pass: p }: { pass: boolean | null }) {
  if (p == null) return null;
  return (
    <span
      className={clsx(
        "ml-1.5 inline-block rounded px-1 py-px text-[10px] font-semibold uppercase leading-tight",
        p ? "bg-bull/15 text-bull" : "bg-bear/15 text-bear"
      )}
    >
      {p ? "Pass" : "Fail"}
    </span>
  );
}

function Row({
  label,
  value,
  note,
  pass: p,
}: {
  label: string;
  value: string;
  note?: string;
  pass?: boolean | null;
}) {
  return (
    <div className="flex items-center justify-between border-b border-border/60 py-2 last:border-0">
      <span className="text-sm text-muted">{label}</span>
      <div className="text-right">
        <span className="font-mono text-sm font-medium tabular-nums">{value}</span>
        {p != null && <Badge pass={p} />}
        {note && <span className="ml-2 text-xs text-muted">{note}</span>}
      </div>
    </div>
  );
}

export default function FundamentalsPanel({ stock }: Props) {
  const pe   = stock.pe_ratio;
  const roe  = stock.roe;
  const roce = stock.roce;
  const de   = stock.debt_equity;
  const eg   = stock.earnings_growth;
  const rg   = stock.revenue_growth;

  return (
    <div className="apple-card p-5">
      {/* Header with overall quality badge */}
      <div className="mb-3 flex items-center justify-between">
        <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">
          Fundamentals
        </h3>
        {stock.fundamental_pass != null && (
          <span
            className={clsx(
              "rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide",
              stock.fundamental_pass
                ? "border-bull/30 bg-bull/10 text-bull"
                : "border-bear/30 bg-bear/10 text-bear"
            )}
          >
            {stock.fundamental_pass ? "Quality ✓" : "Quality ✗"}
          </span>
        )}
      </div>

      <div>
        <Row label="Market Cap"      value={fmtMarketCap(stock.market_cap)} />
        {/* Valuation */}
        <Row
          label="P/E (trailing)"
          value={fmt(pe, 1, "×")}
          pass={pe != null ? pe < 30 : null}
          note="< 30"
        />
        <Row label="P/B"        value={fmt(stock.pb_ratio, 2, "×")} />
        <Row label="EV/EBITDA"  value={fmt(stock.ev_ebitda, 1, "×")} />
        {/* Growth */}
        <Row
          label="Revenue Growth"
          value={fmtPctPlain(rg)}
          pass={rg != null ? rg > 0.10 : null}
          note="> 10%"
        />
        <Row
          label="Earnings Growth"
          value={fmtPctPlain(eg)}
          pass={eg != null ? eg > 0.10 : null}
          note="> 10%"
        />
        {/* Leverage */}
        <Row
          label="Debt / Equity"
          value={fmtNum(de, 2)}
          pass={de != null ? de < 1 : null}
          note="< 1"
        />
        {/* Profitability */}
        <Row
          label="ROE"
          value={fmtPctPlain(roe)}
          pass={roe != null ? roe > 0.15 : null}
          note="> 15%"
        />
        <Row
          label="ROCE"
          value={fmtPctPlain(roce)}
          pass={roce != null ? roce > 0.15 : null}
          note="> 15%"
        />
        <Row label="Gross Margin" value={fmtPctPlain(stock.gross_margin)} />
      </div>
    </div>
  );
}
