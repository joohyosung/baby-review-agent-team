const bannerDocument = `<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    html, body {
      margin: 0;
      padding: 0;
      width: 100%;
      height: 140px;
    }
    .banner-container {
      width: 100%;
      height: 140px;
    }
  </style>
</head>
<body>
  <div class="banner-container">
    <script src="https://ads-partners.coupang.com/g.js"></script>
    <script>
      new PartnersCoupang.G({
        "id": 1039359,
        "template": "carousel",
        "trackingCode": "AF5829598",
        "width": "100%",
        "height": "140",
        "tsource": ""
      });
    </script>
  </div>
</body>
</html>`;

export default function CoupangBanner() {
  return (
    <section
      aria-label="쿠팡파트너스 광고"
      style={{ margin: "32px 0" }}
    >
      <p style={{ fontWeight: 700, marginBottom: 12 }}>
        쿠팡파트너스 광고
      </p>
      <iframe
        title="쿠팡파트너스 다이나믹 배너"
        srcDoc={bannerDocument}
        width="680"
        height="140"
        loading="lazy"
        style={{
          display: "block",
          width: "100%",
          maxWidth: 680,
          border: 0,
        }}
      />
      <p style={{ fontSize: "0.9rem", lineHeight: 1.6, marginTop: 12, fontWeight: 700 }}>
        이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.
      </p>
    </section>
  );
}
