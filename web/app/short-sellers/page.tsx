import { supabaseServer } from "@/lib/supabase";
import { PageHeader } from "@/components/app/page-header";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fmtUsdExact, shortDate } from "@/lib/format";
import { Table,TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

export const dynamic = "force-dynamic";

// One row per short attack (ingest/short_campaigns.py → short_campaigns):
// which known short seller went public against which stock, and the date.
// Prices are Yahoo closes (that day, and the latest close) — nothing computed here.
type Attack = {
  ticker: string;
  firm: string;
  announced: string;
  company: string | null;
  first_url: string | null;
  first_title: string | null;
  first_source: string | null;
  price_announced: number | null;
  price_now: number | null;
  price_now_date: string | null;
};
type EuPos = { holder: string; issuer: string; net_short: number; position_date: string };

const day = shortDate;
const px = (n: number | null) => fmtUsdExact(n, true);

function AttackTable({ rows }: { rows: Attack[] }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Stock</TableHead>
          <TableHead>Short seller</TableHead>
          <TableHead>Date announced</TableHead>
          <TableHead>Source</TableHead>
          <TableHead className="text-right">Price that day</TableHead>
          <TableHead className="text-right">Price now</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={`${r.ticker}|${r.firm}`}>
            <TableCell>
              <span className="font-mono font-medium">{r.ticker}</span>
              {r.company && <span className="ml-2 text-xs text-muted-foreground">{r.company}</span>}
            </TableCell>
            <TableCell>{r.firm}</TableCell>
            <TableCell className="whitespace-nowrap">{day(r.announced)}</TableCell>
            <TableCell className="max-w-[22rem]">
              {r.first_url ? (
                <a href={r.first_url} target="_blank" rel="noreferrer" className="line-clamp-2 text-sm underline-offset-4 hover:underline" title={r.first_title ?? ""}>
                  {r.first_title ?? "link"}
                </a>
              ) : (
                "—"
              )}
              {r.first_source && <span className="text-xs text-muted-foreground">{r.first_source}</span>}
            </TableCell>
            <TableCell className="text-right font-mono tabular-nums">{px(r.price_announced)}</TableCell>
            <TableCell className="text-right font-mono tabular-nums">
              {px(r.price_now)}
              {r.price_now_date && <div className="text-[11px] font-sans text-muted-foreground">{day(r.price_now_date)}</div>}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

export default async function ShortSellersPage() {
  const sb = supabaseServer();
  const [{ data: att }, { data: pos }, { data: eu }] = await Promise.all([
    sb.from("short_campaigns").select("ticker,firm,announced,company,first_url,first_title,first_source,price_announced,price_now,price_now_date").order("announced", { ascending: false }).limit(1000),
    sb.from("portfolio_positions").select("ticker").gt("qty", 0),
    sb.from("eu_short_positions").select("holder,issuer,net_short,position_date,fetched_at").order("position_date", { ascending: false }).limit(200),
  ]);
  const rows = (att ?? []) as Attack[];
  const held = new Set((pos ?? []).map((p) => String(p.ticker)));
  const mine = rows.filter((r) => held.has(r.ticker));
  const others = rows.filter((r) => !held.has(r.ticker));
  const clean = [...held].filter((t) => !mine.some((r) => r.ticker === t)).sort();
  const euRows = (eu ?? []) as (EuPos & { fetched_at: string })[];

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Short sellers"
        description="One row per short attack: a known short seller publicly said they are betting against a stock. US funds don't have to disclose short positions, so the date shown is the first day it became public (the earliest article we found naming the short seller and the company). Prices are Yahoo closing prices."
      />

      <Card size="sm">
        <CardHeader className="border-b">
          <CardTitle className="text-sm">On your stocks</CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          {mine.length === 0 ? <p className="text-sm text-muted-foreground">No known short attack on your stocks.</p> : <AttackTable rows={mine} />}
          {clean.length > 0 && <p className="text-xs text-muted-foreground">No known short attack: {clean.join(", ")}</p>}
        </CardContent>
      </Card>

      {held.has("ASML") && (
        <Card size="sm">
          <CardHeader className="border-b">
            <CardTitle className="text-sm">ASML · Dutch short register (AFM)</CardTitle>
            <CardAction className="text-[11px] text-muted-foreground">EU funds must disclose shorts of 0.5% or more</CardAction>
          </CardHeader>
          <CardContent>
            {euRows.length === 0 ? (
              <p className="text-sm text-muted-foreground">No fund is publicly short 0.5% or more of ASML on the AFM register (checked nightly).</p>
            ) : (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Fund</TableHead>
                    <TableHead className="text-right">Net short (% of shares)</TableHead>
                    <TableHead>Position date</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {euRows.map((r) => (
                    <TableRow key={`${r.holder}|${r.position_date}`}>
                      <TableCell>{r.holder}</TableCell>
                      <TableCell className="text-right font-mono tabular-nums">{r.net_short}%</TableCell>
                      <TableCell>{day(r.position_date)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </CardContent>
        </Card>
      )}

      <Card size="sm">
        <CardHeader className="border-b">
          <CardTitle className="text-sm">Other short attacks</CardTitle>
          <CardAction className="text-[11px] text-muted-foreground">stocks you don't own · newest first</CardAction>
        </CardHeader>
        <CardContent>{others.length === 0 ? <p className="text-sm text-muted-foreground">None found.</p> : <AttackTable rows={others} />}</CardContent>
      </Card>
    </div>
  );
}
