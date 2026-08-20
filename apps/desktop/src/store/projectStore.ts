import { create } from "zustand";
import { Project } from "../api/client";

interface ProjectState {
  currentProject: Project | null;
  setCurrentProject: (p: Project | null) => void;
}

export const useProjectStore = create<ProjectState>((set) => ({
  currentProject: null,
  setCurrentProject: (p) => set({ currentProject: p }),
}));
