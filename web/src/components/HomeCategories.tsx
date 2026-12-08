import Link from "next/link";
import { categories, getCategoryHref } from "@/lib/posts";

const descriptions: Record<string, string> = {
  "수유·이유용품": "젖병·식판·이유식 보관용기",
  "위생·건강용품": "물티슈·목욕·위생용품",
  "먹거리·간식": "이유식·치즈·음료·간식",
  "놀이·학습용품": "장난감·교구·블록",
  "외출·이동용품": "유모차·카시트·외출용품",
};
const order = Object.keys(descriptions);

function CategoryIcon({ name }: { name: string }) {
  const symbol = name === "수유·이유용품" ? <path d="M15 5h10v5l4 6v19H11V16l4-6V5zm0 9h10M12 23h16M16 29h5" />
    : name === "위생·건강용품" ? <><path d="M20 4c-3 5-12 14-12 21a12 12 0 0 0 24 0c0-7-9-16-12-21Z" /><path d="M14 26a6 6 0 0 0 6 6" /></>
    : name === "먹거리·간식" ? <><path d="M20 12c-12-8-17 5-12 15 6 13 9 6 12 6s6 7 12-6c5-10 0-23-12-15Z" /><path d="M20 12c-1-6 3-8 7-9" /></>
    : name === "놀이·학습용품" ? <><path d="M4 20h14v15H4zm18 0h14v15H22zM13 3h14v13H13z" /><path d="M8 20v-3h6v3m12 0v-3h6v3m-15-17V0h6v3" /></>
    : name === "외출·이동용품" ? <><path d="M3 9h5l5 20h20l4-14H10M16 15V5c10-1 17 4 18 10" /><circle cx="16" cy="35" r="3" /><circle cx="30" cy="35" r="3" /></>
    : <><rect x="6" y="6" width="28" height="28" rx="6" /><path d="M13 15h14M13 21h14M13 27h8" /></>;
  return <svg viewBox="0 0 40 40" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{symbol}</svg>;
}

export default function HomeCategories() {
  const sorted = [...categories].sort((a, b) => {
    const ai = order.indexOf(a.name), bi = order.indexOf(b.name);
    return (ai < 0 ? order.length : ai) - (bi < 0 ? order.length : bi);
  });
  return <section className="container topics home-categories" aria-labelledby="topics-title">
    <div className="section-heading"><div><h2 id="topics-title">관심 있는 용품부터</h2><p className="home-category-intro">지금 필요한 용품을 골라 살펴보세요.</p></div><Link className="text-link" href="/categories/">카테고리 전체 보기 →</Link></div>
    <div className="home-category-icon-grid">{sorted.map((category) => <Link className="category-card home-category-tile" key={category.slug} href={getCategoryHref(category.name)}>
      <span className="home-category-icon"><CategoryIcon name={category.name} /></span>
      <h3>{category.name}</h3><p>{descriptions[category.name] ?? category.description}</p>
      <span className="home-category-count">글 {category.count}개 <span aria-hidden="true">→</span></span>
    </Link>)}</div>
    <p className="home-category-scroll-hint">옆으로 넘겨 다른 카테고리도 살펴보세요. <span aria-hidden="true">↔</span></p>
  </section>;
}
