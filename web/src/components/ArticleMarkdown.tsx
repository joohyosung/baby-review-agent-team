import { Children, isValidElement, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import ProductImageCarousel from "@/components/ProductImageCarousel";

import ProductInfoTabs from "@/components/ProductInfoTabs";
import { productInfoGroup, productInfoLabel } from "@/lib/product-info-contract";

type ProductImage = { src: string; alt: string };

type MarkdownNode = { type: string; depth?: number; value?: string; children?: MarkdownNode[]; data?: { hName?: string; hProperties?: Record<string, string> } };

// Presentation metadata only: never rewrite the source Markdown or its text.
function semanticTones(initialSection = "") {
  return (tree: MarkdownNode) => {
    let tone = "";
    let section = initialSection;
    let infoTableUsed = false;
    for (const node of tree.children ?? []) {
      if (node.type === "heading" && node.depth === 2) {
        const label = (node.children ?? []).map((child) => child.value ?? "").join("");
        section = label;
        tone = label === "장점" ? "pros" : label === "단점" ? "cons" : "";
      }
      if (node.type === "table" && section === "상품 정보" && !infoTableUsed) {
        node.data = { hProperties: { "data-product-info": "true" } };
        infoTableUsed = true;
      }
      if (node.type === "table" && section === "종합 후기" && node.children?.[0]?.children?.length === 2) {
        const rows = node.children;
        node.type = "blockquote";
        node.data = { hName: "div", hProperties: { className: "decision-grid" } };
        node.children = [0, 1].map((column) => ({
          type: "blockquote",
          data: { hName: "section", hProperties: { className: "decision-column" } },
          children: rows.map((row, index) => ({
            type: index === 0 ? "heading" : "paragraph",
            ...(index === 0 ? { depth: 3 } : {}),
            children: row.children?.[column]?.children ?? [],
          })),
        }));
      }
      if (tone && node.type === "list") {
        node.data = { hProperties: { className: "readability-points", "data-tone": tone } };
      }
      if (tone && node.type === "heading" && node.depth === 2) {
        node.data = { ...node.data, hProperties: { ...node.data?.hProperties, "data-tone": tone } };
      }
    }

    // A topic may contain several paragraphs, lists or nested headings.
    // Keep all of them in one semantic card until the next peer heading.
    const grouped: MarkdownNode[] = [];
    let card: MarkdownNode | undefined;
    let sectionTone = "";
    for (const node of tree.children ?? []) {
      if (node.type === "heading" && (node.depth ?? 6) <= 2) {
        card = undefined;
        sectionTone = node.depth === 2 ? node.data?.hProperties?.["data-tone"] ?? "" : "";
      }
      if (node.type === "heading" && node.depth === 3) {
        card = undefined;
        if (sectionTone) {
          card = {
            type: "blockquote",
            data: { hName: "section", hProperties: { className: "topic-card", "data-tone": sectionTone } },
            children: [node],
          };
          grouped.push(card);
          continue;
        }
      }
      if (card) card.children?.push(node);
      else grouped.push(node);
    }
    tree.children = grouped;
  };
}

function summaryPresentation() {
  return semanticTones("종합 후기");
}

type SpecRow = { label: ReactNode; value: ReactNode; labelText: string };

function childNodes(node: ReactNode): ReactNode[] {
  return isValidElement<{ children?: ReactNode }>(node) ? Children.toArray(node.props.children) : [];
}

function plainText(node: ReactNode): string {
  return typeof node === "string" || typeof node === "number" ? String(node) : childNodes(node).map(plainText).join("");
}

function ProductInformation({ children, images, basicInfoLabels = [], productInfoContract }: { children: ReactNode; images: ProductImage[]; basicInfoLabels?: string[]; productInfoContract?: string }) {
  const rows: SpecRow[] = Children.toArray(children)
    .filter((section) => isValidElement(section) && section.type === "tbody")
    .flatMap(childNodes)
    .filter((row) => isValidElement(row) && row.type === "tr")
    .map((row) => {
      const cells = childNodes(row);
      return { label: childNodes(cells[0]), value: childNodes(cells[1]), labelText: plainText(cells[0]).trim() };
    });
  const titleRow = rows.find((row) => /^(상품명|품명 및 모델명)$/.test(row.labelText));
  const groups: { title: string; rows: SpecRow[] }[] = [
    { title: "기본 정보", rows: [] },
    { title: rows.some((row) => /보관/.test(row.labelText)) ? "구성과 보관" : "구성과 소재", rows: [] },
    { title: "가격과 평점", rows: [] },
  ];
  for (const row of rows) {
    if (row === titleRow) continue;
    const group = productInfoGroup(row.labelText, productInfoContract, basicInfoLabels);
    if (productInfoLabel(row.labelText, productInfoContract) !== row.labelText) row.label = productInfoLabel(row.labelText, productInfoContract);
    groups[group].rows.push(row);
  }
  return <div className={`product-info-layout product-info-editorial product-info-tabbed${images.length === 0 ? " without-gallery" : ""}`}>
    {images.length > 0 && <div className="product-info-gallery"><ProductImageCarousel images={images} sizing="square" /></div>}
    <div className="product-info-details">
      {titleRow && <div className="product-info-name"><span className="product-info-name-label">{titleRow.label}</span><h3>{titleRow.value}</h3></div>}
      <ProductInfoTabs groups={groups.filter((group) => group.rows.length > 0).map((group) => ({
        title: group.title,
        content: <table aria-label={group.title}><tbody>{group.rows.map((row, index) => <tr key={`${row.labelText}-${index}`}><th scope="row">{row.label}</th><td>{row.value}</td></tr>)}</tbody></table>,
      }))} />
    </div>
  </div>;
}

function markdownComponents(productImages: ProductImage[], basicInfoLabels: string[] = [], productInfoContract?: string): Components {
  return {
    h3: ({ children, node, ...props }) => {
      void node;
      const parts = Array.isArray(children) ? children : [children];
      const first = parts[0];
      const match = typeof first === "string" ? first.match(/^(\d{2})([\s\S]*)$/) : null;
      return <h3 {...props}>{match ? <><span className="topic-number-badge">{match[1]}</span>{match[2]}{parts.slice(1)}</> : children}</h3>;
    },
    table: ({ children, node, ...props }) => {
      const table = <div className="table-scroll"><table {...props}>{children}</table></div>;
      if (node?.properties["data-product-info"] !== "true") return table;
      return <ProductInformation images={productImages} basicInfoLabels={basicInfoLabels} productInfoContract={productInfoContract}>{children}</ProductInformation>;
    },
  };
}

export default function ArticleMarkdown({ content, productImages, purchaseLink, basicInfoLabels = [], productInfoContract }: { content: string; productImages: ProductImage[]; purchaseLink?: ReactNode; basicInfoLabels?: string[]; productInfoContract?: string }) {
  const detailsMarker = "\n## 자세히 살펴보기\n";
  const detailsAt = content.indexOf(detailsMarker);
  if (detailsAt >= 0) {
    const shortBody = content.slice(0, detailsAt);
    const decisionMarker = "\n## 구매 판단\n";
    const decisionAt = shortBody.indexOf(decisionMarker);
    const main = decisionAt < 0 ? shortBody : shortBody.slice(0, decisionAt);
    const decision = decisionAt < 0 ? "" : shortBody.slice(decisionAt + decisionMarker.length);
    const detailBody = content.slice(detailsAt + detailsMarker.length);
    const blocks = detailBody.split(/(?=^### )/m).filter((block) => block.trim());
    return <div className="readability-article">
      <Markdown remarkPlugins={[remarkGfm, semanticTones]} skipHtml components={markdownComponents(productImages, basicInfoLabels, productInfoContract)}>{main}</Markdown>
      <h2 id="purchase-decision">구매 판단</h2>
      <section className="purchase-decision" aria-labelledby="purchase-decision">
        <Markdown remarkPlugins={[remarkGfm]} skipHtml components={markdownComponents([])}>{decision}</Markdown>
      </section>
      {purchaseLink}
      <h2 id="article-details">자세히 살펴보기</h2>
      <p className="readability-detail-note">필요한 주제만 열어보세요.</p>
      <div className="readability-details">
        {blocks.map((block) => {
          const lineEnd = block.indexOf("\n");
          const title = (lineEnd < 0 ? block : block.slice(0, lineEnd)).replace(/^###\s+/, "").trim();
          const body = lineEnd < 0 ? "" : block.slice(lineEnd + 1);
          return <details className="readability-detail" key={title}>
            <summary><h3>{title}</h3><span className="decision-toggle" aria-hidden="true" /></summary>
            <div className="readability-detail-body"><Markdown remarkPlugins={[remarkGfm]} skipHtml components={markdownComponents([])}>{body}</Markdown></div>
          </details>;
        })}
      </div>
    </div>;
  }
  const marker = "\n## 종합 후기\n";
  const splitAt = content.indexOf(marker);
  if (splitAt < 0) {
    return <Markdown remarkPlugins={[remarkGfm, semanticTones]} skipHtml components={markdownComponents(productImages, basicInfoLabels, productInfoContract)}>{content}</Markdown>;
  }

  const before = content.slice(0, splitAt);
  const final = content.slice(splitAt + marker.length);
  const firstHeading = final.search(/^### /m);
  const introduction = firstHeading < 0 ? final : final.slice(0, firstHeading);
  const blocks = firstHeading < 0 ? [] : final.slice(firstHeading).split(/(?=^### )/m).filter((block) => block.trim());
  return (
    <>
      <Markdown remarkPlugins={[remarkGfm, semanticTones]} skipHtml components={markdownComponents(productImages, basicInfoLabels, productInfoContract)}>{before}</Markdown>
      <h2>종합 후기</h2>
      <Markdown remarkPlugins={[remarkGfm, summaryPresentation]} skipHtml components={markdownComponents([])}>{introduction}</Markdown>
      {blocks.length > 0 && <>
        <p className="decision-hint">제목을 누르면 자세한 내용을 볼 수 있어요.</p>
        <div className="decision-flow">
          {blocks.map((block, index) => {
            const lineEnd = block.indexOf("\n");
            const title = (lineEnd < 0 ? block : block.slice(0, lineEnd)).replace(/^###\s+/, "").trim();
            const body = lineEnd < 0 ? "" : block.slice(lineEnd + 1);
            return <details className="decision-item" key={block.slice(0, 80)}>
              <summary>
                <span className="decision-number" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
                <h3>{title}</h3>
                <span className="decision-toggle" aria-hidden="true" />
              </summary>
              <div className="decision-body"><Markdown remarkPlugins={[remarkGfm, semanticTones]} skipHtml components={markdownComponents([])}>{body}</Markdown></div>
            </details>;
          })}
        </div>
      </>}
    </>
  );
}
