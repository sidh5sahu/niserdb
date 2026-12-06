const boardPath = "Detector/Board_0";
const sides = ["FEHR", "FEHL"];
const directoryClass = /^TDirectory(?:File)?$/;
const plotClass = /^(?:TH1|TH2|TGraph)/;
const plotNames = {
    optical: /^D_B\(\d+\)_(.+)_OpticalGroup\(\d+\)$/,
    hybrid: /^D_B\(\d+\)_O\(\d+\)_(.+)_Hybrid\(\d+\)$/,
    cbc: /^D_B\(\d+\)_O\(\d+\)_H\(\d+\)_(.+)_Chip\(\d+\)$/,
};

function splitPath(path) {
    const slash = path.lastIndexOf("/");
    return [slash < 0 ? "" : path.slice(0, slash), path.slice(slash + 1)];
}

function numberedDirectories(keys, pattern) {
    const directories = new Map();
    for (const { fName, fClassName } of keys) {
        const match = directoryClass.test(fClassName) && pattern.exec(fName);
        if (match)
            directories.set(fName, { name: fName, index: Number(match[1]) });
    }
    return [...directories.values()].sort((a, b) => a.index - b.index);
}

function matchingPlot(keys, names, pattern) {
    let best;
    let rank = names.length;
    for (const key of keys) {
        if (!plotClass.test(key.fClassName))
            continue;
        const token = pattern ? pattern.exec(key.fName)?.[1] : key.fName;
        const index = names.indexOf(token);
        if (index >= 0 && (index < rank || (index === rank && key.fCycle > best.fCycle))) {
            rank = index;
            best = key;
        }
    }
    return best && { key: best, token: names[rank] };
}

async function findPlots(file, rules) {
    const plots = new Map();
    const directoryKeys = new Map([["", Promise.resolve(file.fKeys)]]);

    function keysAt(path) {
        if (!directoryKeys.has(path))
            directoryKeys.set(path, readDirectory(path));
        return directoryKeys.get(path);
    }

    async function readDirectory(path) {
        const [parent, name] = splitPath(path);
        const keys = await keysAt(parent);
        if (!keys.some(key => key.fName === name && directoryClass.test(key.fClassName)))
            return [];
        try {
            return (await file.readObject(path)).fKeys;
        } catch {
            return [];
        }
    }

    async function findOpticalGroup() {
        const groups = numberedDirectories(await keysAt(boardPath), /^OpticalGroup_(\d+)$/);
        for (const { name } of groups) {
            const path = `${boardPath}/${name}`;
            const hybrids = numberedDirectories(await keysAt(path), /^Hybrid_(\d+)$/);
            if (hybrids.length)
                return { path, name, hybrids };
        }
    }

    async function scopedPlot(path, names, pattern, location) {
        const match = matchingPlot(await keysAt(path), names, pattern);
        return match && {
            path: `${path}/${match.key.fName}`,
            cycle: match.key.fCycle,
            label: `${match.token} — ${location}`,
        };
    }

    function addPlot(plot) {
        if (plot && !plots.has(plot.path))
            plots.set(plot.path, plot);
    }

    let opticalGroup;
    for (const { scope, names, side, fallback } of rules) {
        if (scope === "literal") {
            for (const path of names) {
                const [parent, name] = splitPath(path);
                const match = matchingPlot(await keysAt(parent), [name]);
                if (match) {
                    addPlot({ path, cycle: match.key.fCycle, label: path });
                    break;
                }
            }
            continue;
        }

        const optical = await (opticalGroup ??= findOpticalGroup());
        if (!optical)
            continue;
        if (scope === "optical" || scope === "monitor-optical") {
            const path = scope === "optical" ? optical.path : `MonitorDQM/${optical.path}`;
            addPlot(await scopedPlot(path, names, plotNames.optical, optical.name));
            continue;
        }

        for (const [offset, hybridSide] of sides.entries()) {
            if (side && side !== hybridSide)
                continue;
            // The first physical hybrid is FEHR; FEHL is exactly one index higher.
            const hybrid = optical.hybrids.find(({ index }) => index === optical.hybrids[0].index + offset);
            if (!hybrid)
                continue;
            const path = `${optical.path}/${hybrid.name}`;
            const location = `${hybridSide} / ${hybrid.name}`;
            if (scope === "hybrid") {
                const plot = await scopedPlot(path, names, plotNames.hybrid, location);
                addPlot(plot);
                if (plot || !fallback)
                    continue;
            }

            const chips = numberedDirectories(await keysAt(path), /^CBC_(\d+)$/);
            const chipNames = scope === "cbc" ? names : fallback;
            const chipPlots = await Promise.all(chips.map(({ name }) =>
                scopedPlot(`${path}/${name}`, chipNames, plotNames.cbc, `${location} / ${name}`)));
            chipPlots.forEach(addPlot);
        }
    }
    return plots;
}

export async function showPotatoGraph(rootfile, graphRule) {
    const status = document.getElementById("potato-root-status");
    const noMatch = "No matching graph in this ROOT file.";
    const listEl = document.getElementById("plot-links");
    const labelEl = document.getElementById("current-plot-label");
    const drawing = document.getElementById("potato-root-drawing");
    let jsroot, file, currentPath = null;
    try {
        jsroot = await import("jsroot");
        file = await jsroot.openFile(rootfile);
    } catch {
        status.textContent = "ROOT file could not be opened.";
        return;
    }

    const plots = await findPlots(file, graphRule);
    if (!plots.size) {
        status.textContent = noMatch;
        return;
    }

    status.textContent = "";

    async function drawSelected(path) {
        const { path: p, cycle } = plots.get(path);
        status.textContent = "Loading ROOT graph…";
        try {
            const object = await file.readObject(p, cycle);
            drawing.hidden = false;
            jsroot.cleanup(drawing);
            await jsroot.draw(drawing, object);
            status.textContent = "";
            currentPath = path;
            updateHighlight();
            labelEl.textContent = plots.get(path).label;
        } catch {
            drawing.hidden = true;
            status.textContent = noMatch;
        }
    }

    function updateHighlight() {
        for (const a of listEl.querySelectorAll("a")) {
            a.classList.toggle("current", a.dataset.path === currentPath);
        }
    }

    for (const { label, path } of plots.values()) {
        const a = document.createElement("a");
        a.href = "#";
        a.dataset.path = path;
        a.textContent = label;
        a.addEventListener("click", (ev) => {
            ev.preventDefault();
            drawSelected(path);
        });
        const li = document.createElement("li");
        li.appendChild(a);
        listEl.appendChild(li);
    }

    const first = plots.keys().next().value;
    await drawSelected(first);
}
