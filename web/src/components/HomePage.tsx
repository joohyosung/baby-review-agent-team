import Link from "next/link";
import SiteHeader from "@/components/SiteHeader";
import SiteFooter from "@/components/SiteFooter";
import HomeArticleList from "@/components/HomeArticleList";
import HomeCategories from "@/components/HomeCategories";

export default function HomePage({ pageNumber }: { pageNumber: number }) {
  return (
    <>
      <a className="skip-link" href="#main">본문으로 이동</a>
      <SiteHeader />
      <main id="main">
        <section className="container hero" aria-labelledby="hero-title">
          <p className="eyebrow">구매 전, 한 번 더 살펴보는 육아용품</p>
          <h1 id="hero-title">아이의 일상에 필요한 용품,<br />차근차근 알아봐요.</h1>
          <p className="hero-description">제품명부터 용량과 구성까지.<br />선택할 때 필요한 정보를 읽기 쉽게 정리합니다.</p>
          <a className="primary-link" href="#articles">새 글 살펴보기 <span aria-hidden="true">↗</span></a>
          <div className="hero-decoration" aria-hidden="true"><span className="shape shape-one" /><span className="shape shape-two" /><span className="shape shape-three" /></div>
        </section>
        <HomeCategories />
        <HomeArticleList pageNumber={pageNumber} />
        <section id="about" className="about" aria-labelledby="about-title">
          <div className="container about-inner">
            <h2 id="about-title">작은 선택에 도움이 되는 기록</h2>
            <div><p>육아용품 정보노트는 상품 정보와 공개 사용평을 살펴보고, 구매 전에 확인할 기준을 정리합니다.</p><Link className="text-link" href="/about/">블로그의 작성 기준 알아보기 →</Link></div>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
