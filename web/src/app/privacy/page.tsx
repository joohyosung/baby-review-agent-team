import PageShell from "@/components/PageShell";
import { pageMetadata } from "@/lib/metadata";
import Link from "next/link";

export const metadata = pageMetadata("개인정보 및 쿠키 안내 | 육아용품 정보노트", "육아용품 정보노트의 방문 통계, 광고, 제휴 링크에서 사용되는 정보와 쿠키 관리 방법을 안내합니다.", "/privacy/");

export default function PrivacyPage() {
  return (
    <PageShell>
      <p className="eyebrow">사이트 이용 안내</p>
      <h1>개인정보 및 쿠키 안내</h1>
      <p className="page-intro">육아용품 정보노트에서 사용하는 방문 통계, 광고 및 외부 서비스에 관한 안내입니다. 적용일: 2026년 10월 15일.</p>
      <div className="info-copy">
        <section><h2>사이트 이용과 방문 통계</h2><p>이 사이트는 회원가입, 댓글, 주문 및 결제 기능을 제공하지 않습니다. 사이트 운영에는 Firebase Hosting을, 방문 통계에는 Google Analytics를 사용합니다. 이들 서비스는 접속 과정에서 IP 주소, 브라우저·기기 정보, 방문한 페이지, 접속 시각 및 이용 이벤트 등을 처리할 수 있습니다. Google Analytics는 방문과 이용 흐름을 파악하기 위해 쿠키 또는 유사 기술을 사용할 수 있습니다.</p><p>상품 구매 링크를 누르면 게시글 주소, 상품 식별자, 링크 위치 및 연결 도메인을 방문 통계에 기록합니다. 이는 사이트 이용을 이해하기 위한 정보이며, 실제 구매 여부나 주문 내역을 의미하지 않습니다.</p></section>
        <section><h2>Google 광고</h2><p>이 사이트에는 Google AdSense 연결 코드가 설치되어 있으며 사이트 승인 및 광고 설정에 따라 광고가 표시될 수 있습니다. Google을 포함한 제3자 광고 제공업체는 쿠키를 사용하여 이용자가 이 사이트나 다른 웹사이트를 방문한 기록을 바탕으로 광고를 게재할 수 있습니다. Google의 광고 쿠키를 통해 Google과 파트너는 이 사이트 및 다른 사이트의 방문 기록에 따른 광고를 제공할 수 있습니다.</p><p>Google 외 광고 제공업체나 광고 네트워크도 광고를 제공하고 쿠키 또는 유사 기술을 사용할 수 있습니다. 서비스 제공업체가 처리하는 정보와 보관 기간은 각 제공업체의 정책 및 이용자의 설정에 따릅니다. 필요한 지역의 광고 동의 설정은 Google의 동의 관리 메시지 등 적용되는 절차를 통해 안내됩니다.</p></section>
        <section><h2>쿠팡파트너스 및 외부 링크</h2><p>일부 글에는 쿠팡파트너스 구매 링크와 배너가 있습니다. 링크를 누르거나 배너를 이용하면 쿠팡 등 외부 서비스로 이동하며, 해당 서비스에서 접속 정보와 제휴 성과 측정을 위한 쿠키 등을 처리할 수 있습니다. 실제 상품 구매와 결제 정보는 판매처에서 처리하며 이 사이트에서 주문 정보를 입력받지 않습니다.</p></section>
        <section><h2>쿠키와 광고 설정 관리</h2><p>브라우저 설정에서 쿠키를 삭제하거나 차단할 수 있습니다. 일부 외부 서비스의 동작이 달라질 수 있습니다. Google 맞춤 광고는 <a href="https://myadcenter.google.com/">Google 광고 설정</a>에서 관리할 수 있고, 참여하는 다른 광고 제공업체의 맞춤 광고 설정은 <a href="https://optout.aboutads.info/">광고 선택 관리 페이지</a>에서 확인할 수 있습니다. 맞춤 광고를 끄더라도 일반 광고가 표시될 수 있습니다.</p><p>Google Analytics 수집을 제한하는 도구는 <a href="https://tools.google.com/dlpage/gaoptout?hl=ko">Google Analytics 차단 브라우저 부가 기능</a>에서 확인할 수 있습니다.</p></section>
        <section><h2>외부 서비스 안내와 문의</h2><p><a href="https://policies.google.com/privacy?hl=ko">Google 개인정보처리방침</a>, <a href="https://policies.google.com/technologies/partner-sites?hl=ko">Google이 파트너 사이트 정보를 사용하는 방법</a>, <a href="https://privacy.coupang.com/ko/center/">쿠팡 개인정보 안내</a>에서 각 서비스의 처리 방식을 확인할 수 있습니다.</p><p>사이트 내용에 관한 문의 방법과 이메일 주소는 <Link href="/contact/">문의 안내</Link>에서 확인할 수 있습니다. 이 안내는 사용하는 서비스나 기능이 변경되면 함께 수정합니다.</p></section>
      </div>
    </PageShell>
  );
}
