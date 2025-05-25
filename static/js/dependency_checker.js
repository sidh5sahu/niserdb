document.addEventListener("DOMContentLoaded", () => {
  if (typeof dependencyStatus === "undefined") return;

  document.querySelectorAll(".invalidate-form").forEach(form => {
    const entityId = form.getAttribute("data-module-id");

    form.addEventListener("submit", function (e) {
      for (const [dependency, moduleMap] of Object.entries(dependencyStatus)) {
        console.log("🔍 Checking dependency:", dependency, "→", entityId);

        if (!moduleMap || !Object.prototype.hasOwnProperty.call(moduleMap, entityId)) {
          e.preventDefault();
          alert(`⚠️ Cannot find ${dependency} info for ${entityId}. It may have already been invalidated or never created.`);
          return;
        }

        const status = moduleMap[entityId];
        console.log("✅ Found status:", status);

        if (status === "true") {
          // Dependency is satisfied, allow form to submit
          return;
        }

        // ❌ Dependency NOT satisfied
        e.preventDefault();
        alert(`Cannot invalidate: ${dependency} for ${entityId} must be invalidated first.`);

        const goToPage = confirm(`Do you want to go to the ${dependency} page to invalidate it now?`);
        if (goToPage) {
          const resolvedModuleId =
            typeof skeletonToModuleMap !== "undefined" && skeletonToModuleMap[entityId]
              ? skeletonToModuleMap[entityId]
              : entityId;

          if (!resolvedModuleId || resolvedModuleId === "None") {
            alert("⚠️ Cannot redirect — no valid module ID found.");
            return;
          }

          const redirectURL = `/workflow_viewer?workflow_name=${encodeURIComponent(dependency)}&module_id=${encodeURIComponent(resolvedModuleId)}`;
          window.location.href = redirectURL;
        }

        return;
      }
    });
  });
});
