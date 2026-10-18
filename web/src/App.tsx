import { useState } from "react";
import { Header } from "./components/Header";
import { ApiKeyContainer } from "./containers/ApiKeyContainer";
import { JobContainer } from "./containers/JobContainer";
import { CreateJobContainer } from "./containers/CreateJobContainer";
import { ReelJobContainer } from "./containers/ReelJobContainer";
import { ReelsContainer } from "./containers/ReelsContainer";
import { useConfig } from "./hooks/useConfig";
import { routeSection, useHashRoute } from "./hooks/useHashRoute";

export function App() {
  const { config, error, reload } = useConfig();
  const [keyDialogOpen, setKeyDialogOpen] = useState(false);
  const [route, navigate] = useHashRoute();
  return (
    <>
      <Header
        section={routeSection(route)}
        onHome={() => navigate({ name: "create" })}
        onOpenSettings={() => setKeyDialogOpen(true)}
      />
      {error && (
        <p className="error-text container" role="alert">
          No se pudo cargar la configuración: {error}
        </p>
      )}
      {config && route.name === "create" && (
        <CreateJobContainer
          config={config}
          onJobCreated={(id) => navigate({ name: "job", id })}
          onConfigureKey={() => setKeyDialogOpen(true)}
        />
      )}
      {config && route.name === "job" && <JobContainer id={route.id} onBack={() => navigate({ name: "create" })} />}
      {config && route.name === "reels" && (
        <ReelsContainer
          config={config}
          onCreated={(id) => navigate({ name: "reel", id })}
          onConfigureKey={() => setKeyDialogOpen(true)}
        />
      )}
      {config && route.name === "reel" && <ReelJobContainer id={route.id} onBack={() => navigate({ name: "reels" })} />}
      {config && keyDialogOpen && (
        <ApiKeyContainer config={config} onChanged={reload} onClose={() => setKeyDialogOpen(false)} />
      )}
      <footer className="page-footer container">ClipMaker · procesamiento local</footer>
    </>
  );
}
