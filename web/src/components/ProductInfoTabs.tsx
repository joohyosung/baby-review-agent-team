"use client";

import { useId, useRef, useState, type ReactNode } from "react";

export default function ProductInfoTabs({ groups }: { groups: { title: string; content: ReactNode }[] }) {
  const [active, setActive] = useState(0);
  const id = useId();
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  return <div className="product-info-tabs">
    <div role="tablist" aria-label="상품 정보 분류" className="product-info-tablist">
      {groups.map((group, index) => <button key={group.title} ref={(node) => { buttons.current[index] = node; }} type="button" role="tab" id={`${id}-tab-${index}`} aria-controls={`${id}-panel-${index}`} aria-selected={active === index} tabIndex={active === index ? 0 : -1} onClick={() => setActive(index)} onKeyDown={(event) => {
        const target = event.key === "ArrowRight" ? (index + 1) % groups.length : event.key === "ArrowLeft" ? (index + groups.length - 1) % groups.length : event.key === "Home" ? 0 : event.key === "End" ? groups.length - 1 : -1;
        if (target < 0) return;
        event.preventDefault(); setActive(target); buttons.current[target]?.focus();
      }}>{group.title}</button>)}
    </div>
    {groups.map((group, index) => <section className="product-spec-group product-info-tabpanel" key={group.title} id={`${id}-panel-${index}`} role="tabpanel" aria-labelledby={`${id}-tab-${index}`} hidden={active !== index} tabIndex={0}>{group.content}</section>)}
  </div>;
}
