/*  dependency_checker.js  */
document.addEventListener("DOMContentLoaded", () => {
  if (!window.dependencyStatus) return;

  function showDependencyModal(blockers) {
    const modal = document.createElement("div");
    modal.id = "dep-modal";
    modal.innerHTML = `
      <div class="dep-backdrop"></div>
      <div class="dep-box">
        <h5 class="dep-title">Please invalidate these entries first:</h5>
        <ol class="dep-list">
          ${blockers
            .map(
              ({ dep, url, targetId }) =>
                `<li>
                   ${dep} <span class="dep-id">(${targetId})</span>
                   <a href="${url}" target="_blank" class="dep-link">Open</a>
                 </li>`
            )
            .join("")}
        </ol>
        <button class="dep-close">Close</button>
      </div>
    `;

    if (!document.getElementById("dep-style")) {
      const css = document.createElement("style");
      css.id = "dep-style";
      css.textContent = `
        #dep-modal {position:fixed; inset:0; z-index:9999; font-family:sans-serif}
        .dep-backdrop {position:absolute; inset:0; background:#0006; backdrop-filter:blur(2px);}
        .dep-box {position:relative; margin:10vh auto; max-width:420px; background:#fff; padding:1rem 1.5rem; border-radius:8px; box-shadow:0 4px 12px rgba(0,0,0,.3);}
        .dep-title {margin-top:0; font-size:1.1rem;}
        .dep-list {padding-left:1.25rem;}
        .dep-list li {margin:0.4rem 0;}
        .dep-link {margin-left:0.5rem;}
        .dep-close {margin-top:0.8rem; padding:0.3rem 0.9rem;}
        .dep-id {color:#666; font-size:0.85em;}
      `;
      document.head.appendChild(css);
    }

    modal.querySelector(".dep-close").onclick = () => modal.remove();
    modal.querySelector(".dep-backdrop").onclick = () => modal.remove();
    document.body.appendChild(modal);
  }

  document.querySelectorAll(".invalidate-form").forEach(form => {
    const entityId = form.dataset.moduleId;

    form.addEventListener("submit", e => {
      const blockers = [];

      for (const [depName, map] of Object.entries(dependencyStatus)) {
        if (!map || map[entityId] !== "true") {
          const targetId =
            (window.skeletonToModuleMap || {})[entityId] || entityId;

          const url =
            `/workflow_viewer?workflow_name=${encodeURIComponent(depName)}` +
            `&module_id=${encodeURIComponent(targetId)}`;

          blockers.push({ dep: depName, url, targetId });
        }
      }

      if (blockers.length === 0) {
        console.log("✅ All dependencies satisfied for", entityId);
        return;
      }

      e.preventDefault();
      console.log("❌ Blocked — unmet deps:", blockers);
      showDependencyModal(blockers);
    });
  });
});
