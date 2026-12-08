"use client";

import { sendGAEvent } from "@next/third-parties/google";
import type { MouseEvent } from "react";

type Props = {
  href: string;
  provider?: string;
  productName: string;
  productId: string;
  articleSlug: string;
};

export default function AffiliatePurchaseLink({ href, provider, productName, productId, articleSlug }: Props) {
  const isNaver = provider === "naver_shopping_connect";
  const store = isNaver ? "네이버" : "쿠팡";
  function recordClick(event: MouseEvent<HTMLAnchorElement>) {
    if (event.defaultPrevented) return;
    try {
      sendGAEvent("event", "affiliate_click", {
        article_slug: articleSlug,
        product_id: productId,
        link_position: "article_bottom",
        link_domain: isNaver ? "naver.me" : "link.coupang.com",
        affiliate_provider: provider || "coupang_partners",
      });
    } catch {
      // 측정 오류가 있어도 원래 구매 링크는 정상적으로 열린다.
    }
  }

  return (
    <a
      className="affiliate-button"
      href={href}
      target="_blank"
      rel="sponsored nofollow noopener noreferrer"
      aria-label={`${productName} ${store}에서 보기 (새 창)`}
      onClick={recordClick}
      onAuxClick={(event) => {
        if (event.button === 1) recordClick(event);
      }}
    >
      {store}에서 상품 보기
    </a>
  );
}
