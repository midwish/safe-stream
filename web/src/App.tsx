import { useEffect, useState } from "react";
import { MemberPage } from "./MemberPage";
import { ReportPage } from "./ReportPage";
import { SetAsidePage } from "./SetAsidePage";
import { StatusPage } from "./StatusPage";

const PAGES = [
  { id: "status", name: "Status" },
  { id: "set-aside", name: "Set aside" },
  { id: "report", name: "Buyer report" },
  { id: "member", name: "Your data" },
];

function readPage(): string {
  const wanted = window.location.hash.replace("#", "");
  for (const page of PAGES) {
    if (page.id === wanted) {
      return wanted;
    }
  }
  return "status";
}

export function App() {
  const [page, setPage] = useState(readPage);

  // The page is kept in the address, so the back button and links work.
  useEffect(() => {
    const update = () => setPage(readPage());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);

  return (
    <>
      <header>
        <h1>Safe Stream</h1>
        <nav aria-label="Pages">
          {PAGES.map((item) => (
            <a key={item.id} href={"#" + item.id} aria-current={item.id === page ? "page" : undefined}>
              {item.name}
            </a>
          ))}
        </nav>
      </header>
      <main>
        {page === "status" && <StatusPage />}
        {page === "set-aside" && <SetAsidePage />}
        {page === "report" && <ReportPage />}
        {page === "member" && <MemberPage />}
      </main>
    </>
  );
}
