import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { toast } from "sonner";

import { createProject, deleteProject, fetchHealth, listProjects } from "@/lib/api";
import type { CreateProjectInput } from "@/lib/types";
import WorkDetail from "./WorkDetail";
import WorksLibrary from "./WorksLibrary";

const PROJECT_PARAM = "project";

function readSelectedProject() {
  const params = new URLSearchParams(window.location.search);
  return params.get(PROJECT_PARAM);
}

function writeSelectedProject(projectId: string | null) {
  const url = new URL(window.location.href);
  if (projectId) {
    url.searchParams.set(PROJECT_PARAM, projectId);
  } else {
    url.searchParams.delete(PROJECT_PARAM);
  }
  window.history.replaceState({}, "", url);
}

const Index = () => {
  const queryClient = useQueryClient();
  const [selectedProjectId, setSelectedProjectId] = useState<string | null>(() => readSelectedProject());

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
      queryClient.invalidateQueries({ queryKey: ["projects"] });
      setSelectedProjectId(snapshot.project.project_id);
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
        setSelectedProjectId(null);
      }
      toast.success(`已删除作品《${result.title}》`);
    },
    onError: (error: Error) => {
      toast.error(error.message);
    },
  });

  useEffect(() => {
    writeSelectedProject(selectedProjectId);
  }, [selectedProjectId]);

  useEffect(() => {
    if (!projectsQuery.data?.length) {
      return;
    }
    if (!selectedProjectId) {
      return;
    }
    if (!projectsQuery.data.some((project) => project.project_id === selectedProjectId)) {
      const timer = window.setTimeout(() => setSelectedProjectId(null), 0);
      return () => window.clearTimeout(timer);
    }
  }, [projectsQuery.data, selectedProjectId]);

  if (selectedProjectId) {
    return (
      <WorkDetail
        projectId={selectedProjectId}
        onBack={() => setSelectedProjectId(null)}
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
      onSelectProject={(projectId) => setSelectedProjectId(projectId)}
      isCreating={createProjectMutation.isPending}
    />
  );
};

export default Index;
