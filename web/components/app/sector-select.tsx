"use client";

import { useRouter } from "next/navigation";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

// Sector dropdown for Fund Moves: each option carries its own /funds URL (built on the
// server so all other filters are kept); choosing one navigates there.
export function SectorSelect({ options, value }: { options: { label: string; href: string }[]; value: string }) {
  const router = useRouter();
  return (
    <Select value={value} onValueChange={(v) => router.push(options.find((o) => o.label === v)?.href ?? "/funds")}>
      <SelectTrigger size="sm" className="w-56">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        <SelectGroup>
          {options.map((o) => (
            <SelectItem key={o.label} value={o.label}>
              {o.label}
            </SelectItem>
          ))}
        </SelectGroup>
      </SelectContent>
    </Select>
  );
}
