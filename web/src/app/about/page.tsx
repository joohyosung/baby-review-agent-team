import type { Metadata } from "next";
import { pageMetadata } from "@/lib/metadata";
import Link from "next/link";
import PageShell from "@/components/PageShell";

export const metadata: Metadata = pageMetadata("블로그 소개 | 육아용품 정보노트", "육아용품 정보노트가 상품 정보와 공개 사용평을 바탕으로 구매 전 확인할 기준을 정리하는 방법을 소개합니다.", "/about/");

export default function AboutPage() {
  return (
    <PageShell>
      <p className="eyebrow">육아용품 정보노트 소개</p>
      <h1>작은 선택에 도움이 되는 기록</h1>
      <p className="page-intro">아이에게 필요한 용품을 고를 때, 상품 설명과 사용평 사이에서 살펴볼 정보를 차근차근 정리합니다.</p>
      <div className="info-copy">
        <section><h2>어떤 글을 쓰나요?</h2><p>컵과 식기, 여행과 외출 용품 등 육아용품의 기본 정보와 사용 상황을 다룹니다. 용량과 구성, 관리 방법처럼 구매 전에 비교할 기준을 살펴봅니다.</p></section>
        <section><h2>어떻게 정리하나요?</h2><p>상품 자료와 공개 사용평을 확인하고, 어떤 상황에서 편리하거나 불편했는지 출처와 함께 정리합니다.</p><p>확인된 자료를 바탕으로 선택 기준을 설명하고, 글에서 참고한 출처를 함께 안내합니다.</p></section>
        <section><h2>가격과 구매 링크</h2><p>글에 안내한 가격과 판매 구성은 구매 시점에 달라질 수 있습니다. 주문 전 판매 페이지에서 옵션과 배송 조건을 확인해 주세요.</p><p>일부 구매 링크에는 쿠팡파트너스 또는 네이버 쇼핑 커넥트 제휴가 적용되며, 이를 통해 구매가 발생하면 일정액의 수수료를 제공받습니다. 배너에는 쿠팡파트너스 제휴가 적용됩니다. 제휴 고지는 해당 페이지에서 함께 안내합니다.</p></section>
        <section><h2>원하는 정보 찾아보기</h2><p><Link href="/categories/">카테고리별 모아보기</Link>에서 관심 있는 용품을 찾고, 각 글 아래의 관련 글을 이어서 살펴볼 수 있습니다. <Link href="/contact/">문의 안내</Link>도 확인해 주세요.</p></section>
      </div>
    </PageShell>
  );
}
