import { redirect } from "next/navigation";

// The sector chart now sits at the top of Fund Moves (/funds), driven by its sector dropdown.
export default function SectorsPage() {
  redirect("/funds");
}
