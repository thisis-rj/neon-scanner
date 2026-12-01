"use client";

import Link from "next/link";
import { useState } from "react";
import { ChevronRightIcon } from "lucide-react";
import { cn } from "cn";
import { fmtUsd } from "@/lib/format";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";

// Sectors page table: one row per chart line (sector), each opening to its sub-industries.
export type Money = { stocks: number; boughtUsd: number; soldUsd: number; netUsd: number; netFunds: number; top: string[] };
export type SubRow = Money & { industry: string; href: string };
export type SectorRowData = Money & { key: string; label: string; href: string; subs: SubRow[] };

function Net({ v }: { v: number }) {
  return (
    <span className={cn("tabular-nums", v > 0 ? "text-positive" : v < 0 ? "text-negative" : "text-muted-foreground")}>
      {v > 0 ? "+" : v < 0 ? "−" : ""}
      {fmtUsd(Math.abs(v))}
    </span>
  );
}

function Cells({ m }: { m: Money }) {
  return (
    <>
      <TableCell className="text-right tabular-nums">{m.stocks}</TableCell>
      <TableCell className="text-right tabular-nums text-positive">{m.boughtUsd ? fmtUsd(m.boughtUsd) : "—"}</TableCell>
      <TableCell className="text-right tabular-nums text-negative">{m.soldUsd ? fmtUsd(m.soldUsd) : "—"}</TableCell>
      <TableCell className="text-right font-medium"><Net v={m.netUsd} /></TableCell>
      <TableCell className="text-right tabular-nums text-muted-foreground">{m.netFunds > 0 ? `+${m.netFunds}` : m.netFunds}</TableCell>
      <TableCell className="pr-4 font-mono text-xs">{m.top.join("  ") || "—"}</TableCell>
    </>
  );
}

export function SectorBreakdown({ rows, openKey }: { rows: SectorRowData[]; openKey?: string | null }) {
  const [open, setOpen] = useState<string[]>(openKey ? [openKey] : []);
  const toggle = (k: string) => setOpen((o) => (o.includes(k) ? o.filter((x) => x !== k) : [...o, k]));
  return (
    <Table>
      <TableHeader>
        <TableRow className="hover:bg-transparent">
          <TableHead className="pl-3">Sector</TableHead>
          <TableHead className="text-right">Stocks</TableHead>
          <TableHead className="text-right">Money in</TableHead>
          <TableHead className="text-right">Money out</TableHead>
          <TableHead className="text-right">Net $ invested</TableHead>
          <TableHead className="text-right" title="Buying funds − selling funds, summed over the stocks">Net funds</TableHead>
          <TableHead className="pr-4">Most $ in</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => {
          const isOpen = open.includes(r.key);
          return [
            <TableRow key={r.key} className="cursor-pointer" onClick={() => toggle(r.key)}>
              <TableCell className="pl-3 font-medium">
                <span className="flex items-center gap-1.5">
                  <ChevronRightIcon className={cn("size-4 text-muted-foreground transition-transform", isOpen && "rotate-90")} />
                  {r.label}
                  <span className="text-xs font-normal text-muted-foreground">({r.subs.length})</span>
                </span>
              </TableCell>
              <Cells m={r} />
            </TableRow>,
            ...(isOpen
              ? r.subs.map((s) => (
                  <TableRow key={`${r.key}|${s.industry}`} className="bg-muted/30">
                    <TableCell className="pl-10 text-sm">
                      <Link href={s.href} className="underline-offset-4 hover:underline" onClick={(e) => e.stopPropagation()}>
                        {s.industry}
                      </Link>
                    </TableCell>
                    <Cells m={s} />
                  </TableRow>
                ))
              : []),
          ];
        })}
      </TableBody>
    </Table>
  );
}
