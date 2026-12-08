import Link from "next/link";

export default function SiteHeader() {
  return (
    <header className="site-header">
      <div className="container header-inner">
        <Link className="brand" href="/" aria-label="육아용품 정보노트 홈">
          <span className="brand-mark" aria-hidden="true">●</span>육아용품 정보노트
        </Link>
        <nav aria-label="주요 메뉴">
          <Link href="/#articles">새 글</Link>
          <Link href="/categories/">카테고리</Link>
          <Link href="/about/">소개</Link>
          <Link href="/contact/">문의</Link>
        </nav>
      </div>
    </header>
  );
}
