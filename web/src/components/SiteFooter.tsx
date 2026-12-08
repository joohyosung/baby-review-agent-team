import Link from "next/link";

export default function SiteFooter() {
  return (
    <footer className="container site-footer">
      <p>© {new Date().getFullYear()} 육아용품 정보노트</p>
      <nav aria-label="하단 메뉴">
        <Link href="/categories/">카테고리</Link>
        <Link href="/about/">블로그 소개</Link>
        <Link href="/contact/">문의 안내</Link>
        <Link href="/privacy/">개인정보 및 쿠키 안내</Link>
      </nav>
    </footer>
  );
}
