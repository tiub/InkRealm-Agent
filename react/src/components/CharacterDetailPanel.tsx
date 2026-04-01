import { Network, ScrollText, UserRound, X } from "lucide-react";

import { formatDate } from "@/lib/story";
import type { CharacterProfile } from "@/lib/types";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "./ui/dialog";
import { ScrollArea } from "./ui/scroll-area";

interface CharacterDetailPanelProps {
  open: boolean;
  character: CharacterProfile | null;
  links: Array<{
    character: CharacterProfile;
    count: number;
    chapters: number[];
  }>;
  onOpenChange: (open: boolean) => void;
}

const CharacterDetailPanel = ({
  open,
  character,
  links,
  onOpenChange,
}: CharacterDetailPanelProps) => {
  if (!character) {
    return null;
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[92vh] w-[96vw] overflow-hidden bg-white p-0 sm:max-w-[1120px]">
        <div className="flex h-[80vh] flex-col">
          <DialogHeader className="border-b border-border px-6 py-5 text-left">
            <div className="flex items-start justify-between gap-4">
              <div>
                <DialogTitle className="font-serif text-2xl">{character.name}</DialogTitle>
                <p className="mt-2 text-sm text-muted-foreground">{character.role}</p>
              </div>
              <button
                className="rounded-full border border-border p-2 text-muted-foreground transition hover:text-foreground"
                onClick={() => onOpenChange(false)}
                type="button"
              >
                <X className="size-4" />
              </button>
            </div>
          </DialogHeader>

          <div className="grid min-h-0 flex-1 xl:grid-cols-[1.1fr_0.9fr]">
            <ScrollArea className="min-h-0 border-r border-border px-6 py-6">
              <div className="space-y-5">
                <div className="rounded-[24px] bg-accent/45 p-5">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <UserRound className="size-4 text-primary" />
                    角色摘要
                  </div>
                  <p className="mt-3 text-sm leading-7 text-muted-foreground">{character.summary}</p>
                </div>

                <div className="rounded-[24px] bg-accent/45 p-5">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <ScrollText className="size-4 text-primary" />
                    档案元信息
                  </div>
                  <div className="mt-4 space-y-2 text-sm leading-7 text-muted-foreground">
                    <div>状态：{character.status}</div>
                    <div>创建于：{formatDate(character.created_at)}</div>
                    <div>最近更新：{formatDate(character.updated_at)}</div>
                  </div>
                </div>

                {Object.keys(character.metadata ?? {}).length ? (
                  <div className="rounded-[24px] bg-accent/45 p-5">
                    <div className="text-sm font-medium">扩展信息</div>
                    <pre className="mt-4 whitespace-pre-wrap text-xs leading-6 text-muted-foreground">
                      {JSON.stringify(character.metadata, null, 2)}
                    </pre>
                  </div>
                ) : null}
              </div>
            </ScrollArea>

            <ScrollArea className="min-h-0 px-6 py-6">
              <div className="space-y-4">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Network className="size-4 text-primary" />
                  章节共现关系
                </div>
                {links.length ? (
                  links.map((link) => (
                    <div key={link.character.character_id} className="rounded-[24px] border border-border bg-accent/35 p-5">
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <div className="font-semibold">{link.character.name}</div>
                          <div className="mt-1 text-xs text-muted-foreground">{link.character.role}</div>
                        </div>
                        <div className="rounded-full bg-white px-3 py-1 text-xs text-muted-foreground">
                          共现 {link.count} 章
                        </div>
                      </div>
                      <div className="mt-3 text-sm leading-7 text-muted-foreground">{link.character.summary}</div>
                      <div className="mt-4 text-xs text-muted-foreground">
                        涉及章节：{link.chapters.sort((left, right) => left - right).join("、")}
                      </div>
                    </div>
                  ))
                ) : (
                  <div className="rounded-[24px] border border-dashed border-border p-5 text-sm text-muted-foreground">
                    目前还没有从章节中观察到稳定的共现关系。
                  </div>
                )}
              </div>
            </ScrollArea>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

export default CharacterDetailPanel;
