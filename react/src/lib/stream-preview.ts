import type { ConversationItem, StreamPreviewItem } from "./types";

type LatestAssistantSnapshot = {
  timestamp: string;
  content: string;
};

function normalizeComparableText(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

function buildLatestAssistantBySender(conversation: ConversationItem[]): Record<string, LatestAssistantSnapshot> {
  const latestBySender: Record<string, LatestAssistantSnapshot> = {};
  for (const item of conversation) {
    if (item.role !== "assistant") {
      continue;
    }
    const senderId = item.sender?.trim();
    if (!senderId) {
      continue;
    }
    const current = latestBySender[senderId];
    if (!current || current.timestamp < item.timestamp) {
      latestBySender[senderId] = {
        timestamp: item.timestamp,
        content: item.content,
      };
    }
  }
  return latestBySender;
}

function previewContentAppearsPersisted(previewContent: string, latestAssistant: LatestAssistantSnapshot | undefined): boolean {
  if (!latestAssistant) {
    return false;
  }
  const normalizedPreview = normalizeComparableText(previewContent);
  if (!normalizedPreview) {
    return false;
  }
  const normalizedAssistant = normalizeComparableText(latestAssistant.content);
  if (!normalizedAssistant) {
    return false;
  }
  return normalizedAssistant.includes(normalizedPreview) || normalizedPreview.includes(normalizedAssistant);
}

export function filterPersistedStreamPreviewItems(
  items: StreamPreviewItem[],
  conversation: ConversationItem[]
): StreamPreviewItem[] {
  const latestAssistantBySender = buildLatestAssistantBySender(conversation);
  return items.filter((item) => {
    if (!(item.content.trim() || item.label.trim())) {
      return false;
    }
    const latestAssistant = latestAssistantBySender[item.sender];
    if (previewContentAppearsPersisted(item.content, latestAssistant)) {
      return false;
    }
    if (!item.updated_at || !latestAssistant) {
      return true;
    }
    return latestAssistant.timestamp < item.updated_at;
  });
}
