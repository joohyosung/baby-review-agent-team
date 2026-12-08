import type { ReactNode } from "react";
import SiteHeader from "@/components/SiteHeader";
import SiteFooter from "@/components/SiteFooter";

export default function PageShell({ children }: { children: ReactNode }) {
  return (
    <>
      <a className="skip-link" href="#main">본문으로 이동</a>
      <SiteHeader />
      <main id="main" className="container info-page">{children}</main>
      <SiteFooter />
    </>
  );
}
