import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";

import { createProject, deleteProject, fetchHealth, listProjects } from "@/lib/api";
import type { CreateProjectInput, NovelProject } from "@/lib/types";
import WorkDetail from "./WorkDetail";
import WorksLibrary from "./WorksLibrary";

const PROJECT_PARAM = "project";
const WORK_DETAIL_QUERY_KEYS = ["tab", "room", "post", "chapter"] as const;

function readSelectedProject(search: string) {
  const params = new URLSearchParams(search);
  return params.get(PROJECT_PARAM);
}

function buildSelectedProjectSearch(search: string, projectId: string | null) {
  const params = new URLSearchParams(search);
  if (projectId) {
    params.set(PROJECT_PARAM, projectId);
  } else {
    params.delete(PROJECT_PARAM);
    for (const key of WORK_DETAIL_QUERY_KEYS) {
      params.delete(key);
    }
  }
  const next = params.toString();
  return next ? `?${next}` : "";
}

const Index = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(() => readSelectedProject(window.location.search));
  const updateSelectedProjectId = useCallback((projectId: string | null) => {
    navigate(
      {
        search: buildSelectedProjectSearch(location.search, projectId),
      },
      { replace: true }
    );
    setSelectedProjectId(projectId);
  }, [location.search, navigate]);

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: async () => (await listProjects()).projects,
  });

  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: fetchHealth,
  });

  const createProjectMutation = useMutation({
    mutationFn: (input: CreateProjectInput) => createProject(input),
    onSuccess: (snapshot) => {
      queryClient.setQueryData(["snapshot", snapshot.project.project_id], snapshot);
      queryClient.setQueryData<NovelProject[]>(["projects"], (current) => {
        const nextProject = snapshot.project;
        const existing = current ?? [];
        return [nextProject, ...existing.filter((project) => project.project_id !== nextProject.project_id)];
      });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      updateSelectedProjectId(snapshot.project.project_id);
      toast.success(`已创建作品《${snapshot.project.title}》`);
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  const deleteProjectMutation = useMutation({
    mutationFn: (projectId: string) => deleteProject(projectId),
    onSuccess: (result, projectId) => {
      queryClient.removeQueries({ queryKey: ["snapshot", projectId] });
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      if (selectedProjectId === projectId) {
        updateSelectedProjectId(null);
      }
      toast.success(`已删除作品《${result.title}》`);
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  useEffect(() => {
    const nextSelectedProjectId = readSelectedProject(location.search);
    if (nextSelectedProjectId !== selectedProjectId) {
      setSelectedProjectId(nextSelectedProjectId);
    }
  }, [location.search, selectedProjectId]);

  useEffect(() => {
    if (!projectsQuery.data?.length) {
      return;
    }
    if (!selectedProjectId) {
      return;
    }
    if (projectsQuery.isFetching) {
      return;
    }
    if (!projectsQuery.data.some((project) => project.project_id === selectedProjectId)) {
      const timer = window.setTimeout(() => updateSelectedProjectId(null), 0);
      return () => window.clearTimeout(timer);
    }
  }, [projectsQuery.data, projectsQuery.isFetching, selectedProjectId, updateSelectedProjectId]);

  if (selectedProjectId) {
    return (
      <WorkDetail
        projectId={selectedProjectId}
        onBack={() => updateSelectedProjectId(null)}
      />
    );
  }

  return (
    <WorksLibrary
      projects={projectsQuery.data ?? []}
      health={healthQuery.data ?? null}
      isLoading={projectsQuery.isLoading}
      onCreateProject={(input) => createProjectMutation.mutateAsync(input)}
      onDeleteProject={(projectId) => deleteProjectMutation.mutateAsync(projectId)}
      deletingProjectId={deleteProjectMutation.isPending ? (deleteProjectMutation.variables ?? null) : null}
      onSelectProject={(projectId) => updateSelectedProjectId(projectId)}
      isCreating={createProjectMutation.isPending}
    />
  );
};

export default Index;
