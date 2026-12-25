/**
 * Shared Proposal 2 Leaflet DivIcon builders used by both trip-map.js and embed-map.js.
 */

import { DivIcon } from "leaflet";

const PIN_SVGS = {
  experience:
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10l9-6 9 6" fill="currentColor" fill-opacity="0.24"/><path d="M5 10v8M9 10v8M15 10v8M19 10v8M3 18h18"/></svg>',
  meal:
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="7" fill="currentColor" fill-opacity="0.22" stroke="none"/><path d="M7 4v7a2 2 0 0 0 4 0V4M9 4v16M17 4v16M14 8c0-2.2 1.3-4 3-4"/></svg>',
  stay:
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="11" width="18" height="6" rx="1.5" fill="currentColor" fill-opacity="0.25"/><path d="M3 7v13M21 11v9M7 11V8a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v3"/></svg>',
  unpaired:
    '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l2.4 6.6L21 12l-6.6 2.4L12 21l-2.4-6.6L3 12l6.6-2.4z" fill="currentColor" fill-opacity="0.25"/></svg>',
};

export function makeSearchPinIcon(label) {
  const inner = label != null ? `<span>${label}</span>` : "";
  return new DivIcon({
    className: "oi-map-divicon",
    html: `<div class="oi-pin pin-search">${inner}</div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -16],
  });
}

export function makeEventPinIcon(kind, isUnpaired = false) {
  const isStay = kind === "stay";
  const isMeal = kind === "meal";
  const unpaired = !isStay && isUnpaired;
  const cls = isStay
    ? "pin-stay"
    : unpaired
      ? "pin-unpaired"
      : isMeal
        ? "pin-meal"
        : "pin-exp";
  const key = isStay ? "stay" : unpaired ? "unpaired" : isMeal ? "meal" : "experience";
  return new DivIcon({
    className: "oi-map-divicon",
    html: `<div class="oi-pin oi-pin-pictogram ${cls}">${PIN_SVGS[key]}</div>`,
    iconSize: [34, 34],
    iconAnchor: [17, 17],
    popupAnchor: [0, -18],
  });
}
