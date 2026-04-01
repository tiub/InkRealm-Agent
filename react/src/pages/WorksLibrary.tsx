import {
  BookOpenText,
  Compass,
  Feather,
  LibraryBig,
  LoaderCircle,
  Plus,
  ScrollText,
  Sparkles,
  Trash2,
} from "lucide-react";
import { useMemo, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { CreateProjectInput, HealthStatus, NovelProject } from "@/lib/types";
import { formatDate } from "@/lib/story";

interface WorksLibraryProps {
  projects: NovelProject[];
  health: HealthStatus | null;
  isLoading: boolean;
  isCreating: boolean;
  deletingProjectId: string | null;
  onSelectProject: (projectId: string) => void;
  onCreateProject: (input: CreateProjectInput) => Promise<unknown>;
  onDeleteProject: (projectId: string) => Promise<unknown>;
}

const genrePalette: Record<string, string> = {
  历史: "from-amber-100 via-orange-50 to-white",
  玄幻: "from-emerald-100 via-teal-50 to-white",
  科幻: "from-sky-100 via-cyan-50 to-white",
  悬疑: "from-slate-100 via-zinc-50 to-white",
};

const NewProjectDialog = ({
  open,
  isCreating,
  onOpenChange,
  onSubmit,
}: {
  open: boolean;
  isCreating: boolean;
  onOpenChange: (value: boolean) => void;
  onSubmit: (input: CreateProjectInput) => Promise<unknown>;
}) => {
  const [title, setTitle] = useState("");
  const [genre, setGenre] = useState("历史");
  const [premise, setPremise] = useState("");

  const genres = ["历史", "玄幻", "科幻", "悬疑", "武侠", "都市"];

  const handleSubmit = async () => {
    await onSubmit({
      title: title.trim(),
      genre: genre.trim(),
      premise: premise.trim(),
    });
    setTitle("");
    setGenre("历史");
    setPremise("");
    onOpenChange(false);
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl border-border bg-white">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2 text-xl">
            <Sparkles className="size-5 text-primary" />
            新建一部小说项目
          </DialogTitle>
        </DialogHeader>
        <div className="space-y-5 pt-2">
          <div className="space-y-2">
            <label className="text-sm font-medium text-foreground">作品名</label>
            <Input
              value={title}
              onChange={(event) => setTitle(event.target.value)}
              placeholder="例如：霸王塾师"
            />
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium text-foreground">题材</label>
            <div className="flex flex-wrap gap-2">
              {genres.map((item) => (
                <button
                  key={item}
                  className={`rounded-full border px-3 py-1.5 text-sm transition ${
                    genre === item
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border bg-accent text-accent-foreground hover:border-primary/40"
                  }`}
                  onClick={() => setGenre(item)}
                  type="button"
                >
                  {item}
                </button>
              ))}
            </div>
          </div>
          <div className="space-y-2">
            <label className="text-sm font-medium text-foreground">故事前提</label>
            <Textarea
              rows={5}
              value={premise}
              onChange={(event) => setPremise(event.target.value)}
              placeholder="例如：主角穿越到楚汉时期，成为项羽的老师，试图改变历史，帮助他打败刘邦。"
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button variant="outline" onClick={() => onOpenChange(false)}>
              取消
            </Button>
            <Button
              onClick={handleSubmit}
              disabled={!title.trim() || !premise.trim() || isCreating}
            >
              {isCreating ? "创建中..." : "创建并进入工作台"}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};

const WorksLibrary = ({
  projects,
  health,
  isLoading,
  isCreating,
  deletingProjectId,
  onCreateProject,
  onDeleteProject,
  onSelectProject,
}: WorksLibraryProps) => {
  const [dialogOpen, setDialogOpen] = useState(false);
  const [pendingDeleteProject, setPendingDeleteProject] = useState<NovelProject | null>(null);

  const stats = useMemo(() => {
    return {
      projects: projects.length,
      updated: projects[0]?.updated_at ?? null,
    };
  }, [projects]);

  const handleDeleteProject = (project: NovelProject) => {
    setPendingDeleteProject(project);
  };

  const handleConfirmDelete = async () => {
    if (!pendingDeleteProject) {
      return;
    }
    try {
      await onDeleteProject(pendingDeleteProject.project_id);
      setPendingDeleteProject(null);
    } catch {
      // Keep dialog open so user can retry or cancel after seeing the toast error.
    }
  };

  return (
    <div className="min-h-screen">
      <div className="mx-auto flex min-h-screen max-w-[1880px] flex-col px-6 py-8 lg:px-10">
        <header className="surface-gradient panel-border rounded-[28px] px-8 py-8">
          <div className="flex flex-col gap-8 lg:flex-row lg:items-start lg:justify-between">
            <div className="max-w-3xl space-y-5">
              <div className="inline-flex items-center gap-2 rounded-full border border-border bg-white/70 px-3 py-1 text-xs font-medium text-muted-foreground">
                <Feather className="size-3.5 text-primary" />
                AgentWorld Studio
              </div>
              <div className="space-y-4">
                <h1 className="max-w-4xl font-serif text-4xl font-semibold tracking-tight text-foreground sm:text-5xl">
                  用频道、智能体和可追溯设定，把长篇小说真正写出来。
                </h1>
                <p className="max-w-2xl text-base leading-7 text-muted-foreground">
                  作品库负责收纳你的世界观，大纲和章节工作台则负责持续推进创作。你只需要给出方向，频道主会带着协作者一起把设定、细纲和章节接续下去。
                </p>
              </div>
              <div className="flex flex-wrap gap-3 text-sm text-muted-foreground">
                <div className="rounded-full border border-border bg-white px-4 py-2">
                  当前项目 {stats.projects} 部
                </div>
                <div className="rounded-full border border-border bg-white px-4 py-2">
                  Provider {health?.model ?? "加载中"}
                </div>
                <div className="rounded-full border border-border bg-white px-4 py-2">
                  最近更新 {formatDate(stats.updated)}
                </div>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-3 lg:w-[420px]">
              <div className="panel-border rounded-2xl bg-white p-4">
                <div className="text-xs uppercase tracking-[0.2em] text-muted-foreground">作品数</div>
                <div className="mt-3 text-3xl font-semibold">{stats.projects}</div>
              </div>
              <div className="panel-border rounded-2xl bg-white p-4">
                <div className="text-xs uppercase tracking-[0.2em] text-muted-foreground">频道协作</div>
                <div className="mt-3 text-3xl font-semibold">3+</div>
              </div>
              <div className="panel-border rounded-2xl bg-white p-4">
                <div className="text-xs uppercase tracking-[0.2em] text-muted-foreground">可追溯链路</div>
                <div className="mt-3 text-3xl font-semibold">完整</div>
              </div>
            </div>
          </div>
        </header>

        <section className="mt-8 grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px] xl:grid-cols-[minmax(0,1fr)_360px] 2xl:grid-cols-[minmax(0,1fr)_400px]">
          <div className="panel-border rounded-[28px] bg-white p-7">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-2xl font-semibold">作品展示页</h2>
                <p className="mt-2 text-sm text-muted-foreground">
                  点击任意作品继续创作，或新建一部作品进入工作台。
                </p>
              </div>
              <Button onClick={() => setDialogOpen(true)}>
                <Plus className="mr-2 size-4" />
                新建作品
              </Button>
            </div>

            <div className="mt-6 grid gap-5 md:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
              {isLoading ? (
                Array.from({ length: 3 }).map((_, index) => (
                  <div
                    key={`placeholder-${index}`}
                    className="panel-border h-[260px] animate-pulse rounded-3xl bg-accent/50"
                  />
                ))
              ) : null}

              {!isLoading && !projects.length ? (
                <button
                  className="col-span-full rounded-[28px] border-2 border-dashed border-border bg-accent/40 px-6 py-16 text-left transition hover:border-primary/50 hover:bg-white"
                  onClick={() => setDialogOpen(true)}
                  type="button"
                >
                  <div className="flex max-w-xl flex-col gap-4">
                    <div className="inline-flex h-12 w-12 items-center justify-center rounded-2xl bg-white text-primary shadow-sm">
                      <Plus className="size-6" />
                    </div>
                    <div>
                      <h3 className="text-xl font-semibold">从第一部作品开始</h3>
                      <p className="mt-2 text-sm leading-7 text-muted-foreground">
                        可以直接把你的核心想法写进去，例如“穿越到楚汉时期，当项羽的老师，帮助他击败刘邦”。
                      </p>
                    </div>
                  </div>
                </button>
              ) : null}

              {projects.map((project) => (
                <button
                  key={project.project_id}
                  className={`rounded-[28px] border border-border bg-white text-left transition hover:-translate-y-1 hover:border-primary/35 hover:shadow-custom`}
                  onClick={() => onSelectProject(project.project_id)}
                  type="button"
                >
                  <div
                    className={`rounded-t-[28px] bg-gradient-to-br px-5 py-6 ${
                      genrePalette[project.genre] ?? "from-amber-50 via-white to-white"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <div className="rounded-full border border-white/70 bg-white/70 px-3 py-1 text-xs font-medium text-muted-foreground">
                        {project.genre}
                      </div>
                      <div className="flex items-center gap-2">
                        <LibraryBig className="size-5 text-primary/60" />
                        <span
                          role="button"
                          aria-label="删除作品"
                          className="inline-flex size-7 items-center justify-center rounded-full border border-red-200 bg-white/80 text-red-600 transition hover:bg-red-50"
                          onClick={(event) => {
                            event.preventDefault();
                            event.stopPropagation();
                            if (!deletingProjectId) {
                              void handleDeleteProject(project);
                            }
                          }}
                        >
                          {deletingProjectId === project.project_id ? (
                            <LoaderCircle className="size-3.5 animate-spin" />
                          ) : (
                            <Trash2 className="size-3.5" />
                          )}
                        </span>
                      </div>
                    </div>
                    <h3 className="mt-10 font-serif text-2xl font-semibold">{project.title}</h3>
                  </div>
                  <div className="space-y-4 px-5 py-5">
                    <p className="line-clamp-4 text-sm leading-7 text-muted-foreground">{project.premise}</p>
                    <div className="flex items-center justify-between text-xs text-muted-foreground">
                      <span className="inline-flex items-center gap-1.5">
                        <ScrollText className="size-3.5" />
                        已创建工作台
                      </span>
                      <span>{formatDate(project.updated_at)}</span>
                    </div>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <aside className="space-y-6">
            <div className="panel-border rounded-[28px] bg-white p-6">
              <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
                <Compass className="size-4 text-primary" />
                进入之后你会看到
              </div>
              <div className="mt-5 space-y-4">
                {[
                  {
                    title: "频道讨论",
                    description: "左侧频道切换，中间对话，右侧看频道主、协作者、公告、已确认设定和活动流。",
                  },
                  {
                    title: "项目概览",
                    description: "查看大纲、设定来源、角色档案、伏笔状态和一致性复盘。",
                  },
                  {
                    title: "章节细节",
                    description: "按章查看 brief、草稿、章节状态、角色出现和伏笔推进。",
                  },
                ].map((item) => (
                  <div key={item.title} className="rounded-2xl bg-accent/55 p-4">
                    <h3 className="font-medium">{item.title}</h3>
                    <p className="mt-2 text-sm leading-7 text-muted-foreground">{item.description}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="panel-border rounded-[28px] bg-white p-6">
              <div className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
                <BookOpenText className="size-4 text-primary" />
                推荐尝试
              </div>
              <div className="mt-4 rounded-2xl bg-accent/60 p-5">
                <h3 className="font-serif text-xl font-semibold">楚汉改写计划</h3>
                <p className="mt-3 text-sm leading-7 text-muted-foreground">
                  穿越到楚汉时期，当项羽的老师，帮助他从政治、军纪、盟友和舆论四条线重写结局。
                </p>
              </div>
            </div>
          </aside>
        </section>
      </div>

      <AlertDialog
        open={Boolean(pendingDeleteProject)}
        onOpenChange={(open) => {
          if (!open && !deletingProjectId) {
            setPendingDeleteProject(null);
          }
        }}
      >
        <AlertDialogContent className="border-border bg-white sm:max-w-[480px]">
          <AlertDialogHeader className="space-y-3 text-left">
            <AlertDialogTitle className="text-xl font-semibold">确认删除作品？</AlertDialogTitle>
            <AlertDialogDescription className="text-sm leading-7 text-muted-foreground">
              作品 <span className="font-medium text-foreground">《{pendingDeleteProject?.title ?? ""}》</span>{" "}
              删除后将无法恢复，相关设定、章节与链路记录也会一起移除。
            </AlertDialogDescription>
          </AlertDialogHeader>
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            此操作不可逆，请谨慎确认。
          </div>
          <AlertDialogFooter>
            <AlertDialogCancel disabled={Boolean(deletingProjectId)}>取消</AlertDialogCancel>
            <AlertDialogAction
              className="bg-red-600 hover:bg-red-600/90"
              onClick={(event) => {
                event.preventDefault();
                void handleConfirmDelete();
              }}
              disabled={Boolean(deletingProjectId)}
            >
              {deletingProjectId ? <LoaderCircle className="size-4 animate-spin" /> : <Trash2 className="size-4" />}
              确认删除
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>

      <NewProjectDialog
        open={dialogOpen}
        isCreating={isCreating}
        onOpenChange={setDialogOpen}
        onSubmit={onCreateProject}
      />
    </div>
  );
};

export default WorksLibrary;
