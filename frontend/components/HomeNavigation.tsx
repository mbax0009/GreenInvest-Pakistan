"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Brand } from "./Brand";
import { ArrowIcon, MenuIcon } from "./Icons";

export function HomeNavigation() {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      trigger.current?.focus();
    };
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [open]);

  return <>
    <header className="studio-nav page-width">
      <Brand />
      <nav aria-label="Primary navigation" className="studio-desktop-nav">
        <a href="#how">How it works</a>
        <Link href="/impact/">Project impact</Link>
        <a href="#windows">Windows app</a>
        <Link className="button button-lime" href="/calculator/?mode=recommend">Start my decision <ArrowIcon /></Link>
      </nav>
      <button ref={trigger} type="button" className="studio-menu" aria-label={open ? "Close navigation" : "Open navigation"} aria-controls="home-mobile-navigation" aria-expanded={open} onClick={() => setOpen(!open)}><MenuIcon /></button>
    </header>
    <nav id="home-mobile-navigation" className="studio-mobile-nav page-width" aria-label="Mobile navigation" hidden={!open} onClick={() => setOpen(false)}>
      <a href="#how">How it works</a>
      <Link href="/impact/">Project impact</Link>
      <a href="#windows">Windows app</a>
      <Link href="/calculator/?mode=recommend">Start my decision <ArrowIcon /></Link>
    </nav>
  </>;
}
