"use client";

import Image from "next/image";
import { useEffect, useRef, useState, type TouchEvent as ReactTouchEvent } from "react";

type ProductImage = { src: string; alt: string };

export default function ProductImageCarousel({ images, sizing = "table" }: { images: ProductImage[]; sizing?: "table" | "square" }) {
  const [activeIndex, setActiveIndex] = useState(0);
  const [imageRatios, setImageRatios] = useState<Record<string, number>>({});
  const carouselRef = useRef<HTMLElement>(null);
  const [tableHeight, setTableHeight] = useState<number | null>(null);
  const [failedImages, setFailedImages] = useState<Set<string>>(() => new Set());
  const touchStart = useRef<{ x: number; y: number } | null>(null);
  const show = (index: number) => setActiveIndex((index + images.length) % images.length);
  const handleTouchStart = (event: ReactTouchEvent<HTMLDivElement>) => {
    const point = event.touches[0];
    touchStart.current = point ? { x: point.clientX, y: point.clientY } : null;
  };
  const handleTouchEnd = (event: ReactTouchEvent<HTMLDivElement>) => {
    const start = touchStart.current;
    touchStart.current = null;
    const point = event.changedTouches[0];
    if (!start || !point) return;
    const deltaX = start.x - point.clientX;
    const deltaY = Math.abs(start.y - point.clientY);
    if (Math.abs(deltaX) < 40 || Math.abs(deltaX) <= deltaY) return;
    show(activeIndex + (deltaX > 0 ? 1 : -1));
  };
  const handleTouchCancel = () => { touchStart.current = null; };
  const markImageFailed = (src: string) => {
    setFailedImages((previous) => {
      if (previous.has(src)) return previous;
      const next = new Set(previous);
      next.add(src);
      return next;
    });
  };

  useEffect(() => {
    if (sizing === "square") return;
    const layout = carouselRef.current?.closest(".product-info-layout");
    const table = layout?.querySelector(".table-scroll");
    if (!table) return;
    const updateHeight = () => setTableHeight(table.getBoundingClientRect().height);
    updateHeight();
    const observer = new ResizeObserver(updateHeight);
    observer.observe(table);
    return () => observer.disconnect();
  }, [sizing]);

  if (images.length === 0) return null;

  const imageDots = <div className="product-carousel-dots" aria-label="이미지 선택">
              {images.map((image, index) => (
                <button
                  key={image.src}
                  type="button"
                  className={index === activeIndex ? "product-carousel-dot is-active" : "product-carousel-dot"}
                  aria-label={`${index + 1}번 이미지 보기`}
                  aria-current={index === activeIndex ? "true" : undefined}
                  onClick={() => show(index)}
                />
              ))}
            </div>;

  return (
    <section ref={carouselRef} className={`product-carousel${sizing === "square" ? " product-carousel-square" : ""}`} aria-label="상품 이미지 갤러리" style={sizing === "square" ? undefined : { height: tableHeight ? `${tableHeight}px` : "280px" }}>
      <div
        className="product-carousel-window"
        style={sizing === "square" ? { aspectRatio: imageRatios[images[activeIndex]?.src] ?? 1 } : undefined}
        onTouchStart={handleTouchStart}
        onTouchEnd={handleTouchEnd}
        onTouchCancel={handleTouchCancel}
      >
        <div className="product-carousel-track" style={{ transform: `translateX(-${activeIndex * 100}%)` }}>
          {images.map((image) => (
            <div className="product-carousel-slide" key={image.src} aria-hidden={images[activeIndex]?.src !== image.src}>
              {failedImages.has(image.src) ? (
                <div className="product-carousel-fallback" role="img" aria-label={`${image.alt} - 이미지를 불러올 수 없습니다`}>
                  이미지를 불러올 수 없습니다
                </div>
              ) : (
                <Image
                  src={image.src}
                  alt={image.alt}
                  width={1000}
                  height={1000}
                  sizes="(max-width: 620px) 100vw, 42vw"
                  priority={image === images[0]}
                  onLoad={(event) => {
                    const loaded = event.currentTarget;
                    if (loaded.naturalWidth && loaded.naturalHeight) {
                      const ratio = loaded.naturalWidth / loaded.naturalHeight;
                      setImageRatios((previous) => previous[image.src] === ratio ? previous : { ...previous, [image.src]: ratio });
                    }
                  }}
                  onError={() => markImageFailed(image.src)}
                />
              )}
            </div>
          ))}
        </div>
        {images.length > 1 && (
          <>
            <button className="product-carousel-arrow product-carousel-prev" type="button" aria-label="이전 상품 이미지" onClick={() => show(activeIndex - 1)}>‹</button>
            <button className="product-carousel-arrow product-carousel-next" type="button" aria-label="다음 상품 이미지" onClick={() => show(activeIndex + 1)}>›</button>
            {sizing === "table" && imageDots}
          </>
        )}
        {sizing === "square" && <span className="product-carousel-count">{activeIndex + 1} / {images.length}</span>}
      </div>
      {sizing === "square" && images.length > 1 && imageDots}
    </section>
  );
}
