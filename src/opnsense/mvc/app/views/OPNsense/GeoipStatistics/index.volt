<style>
    #geoip-statistics {
        --geoip-allowed-color: #2066a6;
        --geoip-blocked-color: #b91c1c;
    }
    @supports (color: light-dark(black, white)) {
        #geoip-statistics {
            --geoip-allowed-color: light-dark(#2066a6, #89c4ff);
            --geoip-blocked-color: light-dark(#b91c1c, #ff9494);
        }
    }
    #geoip-statistics .geoip-allowed { color: var(--geoip-allowed-color); }
    #geoip-statistics .geoip-blocked { color: var(--geoip-blocked-color); }
</style>
<div class="content-box" id="geoip-statistics">
    <div class="table-responsive">
        <div class="form-inline" style="padding: 15px 0;">
            <label for="geoip-period">{{ lang._('Period') }}</label>
            <select id="geoip-period" class="form-control">
                <option value="today">{{ lang._('Today') }}</option>
                <option value="yesterday">{{ lang._('Yesterday') }}</option>
                <option value="last7">{{ lang._('Last 7 days') }}</option>
                <option value="last30">{{ lang._('Last 30 days') }}</option>
                <option value="year">{{ lang._('This year') }}</option>
            </select>
            <button type="button" class="btn btn-default" id="geoip-refresh">
                <i class="fa fa-refresh"></i> {{ lang._('Refresh') }}
            </button>
            <label class="checkbox-inline" style="margin-right: 12px;"><input type="checkbox" id="geoip-auto" checked> {{ lang._('Auto-refresh (30 s)') }}</label>
            <a class="btn btn-default" href="/ui/geoipstatistics/settings">
                <i class="fa fa-cog"></i> {{ lang._('Settings') }}
            </a>
        </div>

        <div id="geoip-messages" role="status" aria-live="polite">
            <div class="alert alert-info" id="geoip-loading">{{ lang._('Loading GeoIP statistics') }}</div>
            <div class="alert alert-warning hidden" id="geoip-unavailable">{{ lang._('No statistics database is available. Start the collector first.') }}</div>
            <div class="alert alert-danger hidden" id="geoip-error">{{ lang._('Unable to read GeoIP statistics.') }}</div>
            <div class="alert alert-warning hidden" id="geoip-incomplete">{{ lang._('Not all days in the selected period have a collected log file.') }}</div>
            <div class="alert alert-info hidden" id="geoip-no-pass">{{ lang._('No logged allow rules selected. Allowed traffic and block rates are unavailable.') }}</div>
            <div class="alert alert-info hidden" id="geoip-no-block">{{ lang._('No logged block rules selected. Blocked traffic and block rates are unavailable.') }}</div>
            <div class="alert alert-warning hidden" id="geoip-stale">{{ lang._('No recent collection cycle. Check the collector settings and service.') }}</div>
            <div class="alert alert-warning hidden" id="geoip-malformed">{{ lang._('Some collected log records could not be parsed.') }}</div>
        </div>

        <div id="geoip-result" class="hidden">
            <div class="row">
                <div class="col-sm-3"><div class="well well-sm">
                    <span class="text-muted">{{ lang._('Logged allowed packets') }}</span>
                    <h3 id="geoip-allowed" class="geoip-allowed" style="margin: 6px 0;">–</h3>
                </div></div>
                <div class="col-sm-3"><div class="well well-sm">
                    <span class="text-muted">{{ lang._('Logged blocked packets') }}</span>
                    <h3 id="geoip-total" class="geoip-blocked" style="margin: 6px 0;">–</h3>
                </div></div>
                <div class="col-sm-3"><div class="well well-sm">
                    <span class="text-muted">{{ lang._('Block rate (logged packets)') }}</span>
                    <h3 id="geoip-rate" style="margin: 6px 0;">–</h3>
                </div></div>
                <div class="col-sm-3"><div class="well well-sm">
                    <span class="text-muted">{{ lang._('Days with collected logs') }}</span>
                    <h3 id="geoip-days" style="margin: 6px 0;">–</h3>
                </div></div>
            </div>
            <p class="text-muted">
                <span id="geoip-range"></span> · {{ lang._('Report generated') }}:
                <span id="geoip-generated"></span>
                · {{ lang._('Last collection') }}: <span id="geoip-collected">–</span>
            </p>
            <div class="panel panel-default">
                <div class="panel-heading form-inline" style="display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px;">
                    <strong>{{ lang._('World map') }}</strong>
                    <select id="geoip-map-metric" class="form-control" style="width:auto;min-width:160px;max-width:100%;height:auto;min-height:36px;line-height:normal;padding:6px 28px 6px 12px;" aria-label="{{ lang._('World map metric') }}">
                        <option value="blocked">{{ lang._('Blocked packets') }}</option>
                        <option value="allowed">{{ lang._('Allowed packets') }}</option>
                    </select>
                </div>
                <div class="panel-body">
                    <svg id="geoip-map" viewBox="0 0 1000 500" width="100%" role="group" aria-label="{{ lang._('Country traffic map') }}" style="max-height: 430px;"></svg>
                    <div id="geoip-map-legend" aria-label="{{ lang._('Packet count ranges') }}" style="display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;margin:10px 0 12px;"></div>
                    <p id="geoip-map-selection" role="status" aria-live="polite"></p>
                    <p class="help-block" id="geoip-map-note"></p>
                    <p class="help-block">{{ lang._('Natural Earth, public domain. Small territories may only appear in the table.') }}</p>
                </div>
            </div>
            <div class="panel panel-default">
                <div class="panel-heading"><strong>{{ lang._('Traffic over time') }}</strong></div>
                <div class="panel-body">
                    <p class="text-muted"><span class="geoip-allowed">●</span> {{ lang._('Allowed packets') }} &nbsp; <span class="geoip-blocked">●</span> {{ lang._('Blocked packets') }}</p>
                    <svg id="geoip-trend" viewBox="0 0 900 250" width="100%" role="group" aria-label="{{ lang._('Traffic timeline') }}" style="max-height: 280px;"></svg>
                    <div class="hidden" id="geoip-current-bucket" style="border-left:3px solid #c99a36;padding:8px 12px;margin:6px 0 12px; background:rgba(201,154,54,.09);">
                        <strong id="geoip-current-label"></strong>
                        <span class="text-muted" style="margin-left:10px;">{{ lang._('Shown in the trend once the period is complete.') }}</span>
                        <div style="display:flex;flex-wrap:wrap;gap:4px 20px;margin-top:3px;">
                            <span class="geoip-allowed">{{ lang._('Allowed packets') }}: <strong id="geoip-current-allowed"></strong></span>
                            <span class="geoip-blocked">{{ lang._('Blocked packets') }}: <strong id="geoip-current-blocked"></strong></span>
                        </div>
                    </div>
                    <p class="help-block hidden" id="geoip-hourly-partial">{{ lang._('Earlier daily totals have no hourly breakdown. Hourly values show only newly collected records.') }}</p>
                </div>
            </div>
            <table class="table table-striped table-condensed" id="geoip-table">
                <thead>
                    <tr>
                        <th scope="col" aria-sort="none"><button type="button" class="btn btn-link geoip-sort" data-sort="country" style="padding:0;color:inherit;">{{ lang._('Country') }} <span class="geoip-sort-arrow" aria-hidden="true">⇅</span></button></th>
                        <th scope="col" class="text-right" aria-sort="none"><button type="button" class="btn btn-link geoip-sort" data-sort="allowed" style="padding:0;color:inherit;">{{ lang._('Allowed packets') }} <span class="geoip-sort-arrow" aria-hidden="true">⇅</span></button></th>
                        <th scope="col" class="text-right" aria-sort="none"><button type="button" class="btn btn-link geoip-sort" data-sort="blocked" style="padding:0;color:inherit;">{{ lang._('Blocked packets') }} <span class="geoip-sort-arrow" aria-hidden="true">⇅</span></button></th>
                        <th scope="col" class="text-right" aria-sort="descending"><button type="button" class="btn btn-link geoip-sort" data-sort="total" style="padding:0;color:inherit;">{{ lang._('Total') }} <span class="geoip-sort-arrow" aria-hidden="true">▼</span></button></th>
                        <th scope="col" class="text-right" aria-sort="none"><button type="button" class="btn btn-link geoip-sort" data-sort="rate" style="padding:0;color:inherit;">{{ lang._('Block rate') }} <span class="geoip-sort-arrow" aria-hidden="true">⇅</span></button></th>
                    </tr>
                </thead>
                <tbody></tbody>
            </table>
            <p class="text-muted">{{ lang._('Unknown country') }}: <span id="geoip-unknown">–</span> · <span id="geoip-retention-note"></span></p>
            <p id="geoip-empty" class="text-muted hidden">{{ lang._('No matching records collected for this period.') }}</p>
            <p class="text-muted">
                {{ lang._('Statistics include logged packets only. Colors indicate volume, not country risk. Collected log files do not guarantee complete traffic coverage.') }}
            </p>
        </div>
    </div>
    <div id="geoip-report-labels" class="hidden">
        <span data-label="unknown">{{ lang._('Unknown') }}</span>
        <span data-label="allowed">{{ lang._('Allowed packets') }}</span>
        <span data-label="blocked">{{ lang._('Blocked packets') }}</span>
        <span data-label="map-unavailable">{{ lang._('World map unavailable.') }}</span>
        <span data-label="map-unmapped">{{ lang._('Packets without a drawable country') }}</span>
        <span data-label="map-prompt">{{ lang._('Select a country for details') }}</span>
        <span data-label="map-no-rules">{{ lang._('No logged rules selected for this traffic type') }}</span>
        <span data-label="retention">{{ lang._('Statistics retention') }}</span>
        <span data-label="unlimited">{{ lang._('Indefinite') }}</span>
        <span data-label="days">{{ lang._('days') }}</span>
        <span data-label="retention-floor">{{ lang._('Data not retained before') }}</span>
        <span data-label="current-hour">{{ lang._('Current hour') }}</span>
        <span data-label="current-day">{{ lang._('Current day') }}</span>
    </div>
</div>

<script>
$(function () {
    "use strict";
    const root = $("#geoip-statistics");
    const numbers = new Intl.NumberFormat();
    const percentages = new Intl.NumberFormat(undefined, {style: "percent", maximumFractionDigits: 1});
    let displayNames = null;
    try {
        displayNames = new Intl.DisplayNames([navigator.language], {type: "region"});
    } catch (e) {
        // Country codes remain usable on older browsers.
    }
    let report = null;
    let active = false;
    let mapData = null;
    let mapFailed = false;
    let currentPeriod = null;
    let mapCountry = null;
    let sortKey = "total";
    let sortAscending = false;
    const countryCollator = new Intl.Collator(undefined, {sensitivity:"base"});
    const label = (name) => $("#geoip-report-labels [data-label='" + name + "']").text();
    const svgNS = "http://www.w3.org/2000/svg";
    function svg(tag, attrs, value) {
        const node = document.createElementNS(svgNS, tag);
        Object.keys(attrs || {}).forEach(key => node.setAttribute(key, attrs[key]));
        if (value !== undefined) node.textContent = value;
        return node;
    }
    const available = (action) => report && Array.isArray(action === "blocked" ? report.rules : report.pass_rules) &&
        (action === "blocked" ? report.rules : report.pass_rules).length > 0;
    const valueFor = (action, n) => available(action) ? numbers.format(n) : "–";
    const rate = (row) => available("blocked") && available("allowed") && row.blocked + row.allowed > 0 ?
        percentages.format(row.blocked / (row.blocked + row.allowed)) : "–";
    function chooseCountry(code) {
        mapCountry = code;
        renderMapSelection();
        $("#geoip-table tbody tr").removeClass("active").filter(function () { return $(this).data("country") === code; }).addClass("active");
        $("#geoip-map path").each(function () {
            this.setAttribute("stroke-width", this.getAttribute("data-country") === code ? "2" : ".45");
            this.setAttribute("stroke", this.getAttribute("data-country") === code ? "#222" : "#aaa");
        });
    }
    function renderMapSelection() {
        const item = currentPeriod && currentPeriod.countries.find(row => row.country === mapCountry);
        $("#geoip-map-selection").text(mapCountry ?
            countryName(mapCountry) + " · " + label("allowed") + ": " + valueFor("allowed", item ? item.allowed : 0) +
            " · " + label("blocked") + ": " + valueFor("blocked", item ? item.blocked : 0) : label("map-prompt"));
    }
    function mapColorScale(metric, maximum) {
        // Discrete count ranges are easier to compare than a continuous
        // log gradient, particularly among the busiest countries. Expand
        // the ranges for larger reporting periods, always showing the exact
        // thresholds in the legend. Zero is distinct from any activity.
        const factor = Math.max(1, Math.round(maximum / 6500));
        const limits = [0, 1, 10 * factor, 100 * factor, 500 * factor,
                        1000 * factor, 2500 * factor, 5000 * factor];
        const palette = metric === "blocked" ?
            ["#dedede", "#fff2b0", "#ffd54f", "#ffab40", "#f57c00", "#ef4444", "#b91c1c", "#7f1d1d"] :
            ["#dedede", "#e1efff", "#b8d7f6", "#86b7e7", "#5895ce", "#2b73b5", "#1a518b", "#102f58"];
        return limits.map((min, index) => ({min, max: index < limits.length - 1 ? limits[index + 1] - 1 : Infinity, color: palette[index]}));
    }
    function mapShade(bins, count) {
        const bin = bins.find(item => count >= item.min && count <= item.max);
        return bin ? bin.color : bins[0].color;
    }
    function renderMap() {
        if (!currentPeriod) return;
        const map = document.getElementById("geoip-map");
        map.replaceChildren();
        if (!mapData) {
            $("#geoip-map-note").text(mapFailed ? label("map-unavailable") : "");
            return;
        }
        const metric = $("#geoip-map-metric").val();
        const byCode = new Map(currentPeriod.countries.map(row => [row.country, row]));
        const drawable = new Set(mapData.filter(shape => shape.code).map(shape => shape.code));
        const max = Math.max(0, ...currentPeriod.countries.filter(row => drawable.has(row.country)).map(row => row[metric]));
        const bins = mapColorScale(metric, max);
        const metricAvailable = available(metric);
        const shade = n => mapShade(bins, metricAvailable ? n : 0);
        const legend = $("#geoip-map-legend").empty();
        if (metricAvailable) {
            for (const bin of bins) {
                const range = bin.min === bin.max ? numbers.format(bin.min) :
                    !Number.isFinite(bin.max) ? "≥ " + numbers.format(bin.min) :
                    numbers.format(bin.min) + "–" + numbers.format(bin.max);
                legend.append($("<span>", {style: "display:inline-flex;align-items:center;gap:5px;white-space:nowrap;"}).append(
                    $("<span>", {"aria-hidden": "true", style: "display:inline-block;width:20px;height:14px;border:1px solid #aaa;border-radius:2px;"}).css("background-color", bin.color),
                    $("<span>").text(range)
                ));
            }
        } else {
            legend.append($("<span>", {class:"text-muted"}).text(label("map-no-rules")));
        }
        for (const shape of mapData) {
            const item = byCode.get(shape.code);
            const node = svg("path", {d: shape.path, fill: shade(item ? item[metric] : 0),
                stroke: "#aaa", "stroke-width": ".45", "fill-rule": "evenodd", "data-country": shape.code || ""});
            if (shape.code) {
                const description = countryName(shape.code) + " · " + label(metric) + ": " + valueFor(metric, item ? item[metric] : 0);
                node.append(svg("title", {}, description));
                node.setAttribute("tabindex", "0");
                node.setAttribute("role", "button");
                node.setAttribute("aria-label", description);
                node.style.cursor = "pointer";
                node.addEventListener("click", () => chooseCountry(shape.code));
                node.addEventListener("keydown", event => {
                    if (event.key === "Enter" || event.key === " ") { event.preventDefault(); chooseCountry(shape.code); }
                });
            }
            map.append(node);
        }
        const unmapped = currentPeriod.countries.filter(row => !drawable.has(row.country)).reduce((n, row) => n + row[metric], 0);
        $("#geoip-map-note").text(label("map-unmapped") + ": " + valueFor(metric, unmapped));
        chooseCountry(mapCountry);
    }
    function splitTrend(data) {
        // Keep the original values for the live readout, but never connect an
        // incomplete hour/day to the history line or include it in its scale.
        return {
            current: data.find(row => row.in_progress === true) || null,
            completed: data.map(row => row.in_progress === true ?
                {...row, allowed: null, blocked: null} : row)
        };
    }
    function renderTrend(period) {
        const graph = document.getElementById("geoip-trend");
        graph.replaceChildren();
        const data = period.series || [];
        const {current, completed} = splitTrend(data);
        show("#geoip-current-bucket", Boolean(current));
        show("#geoip-hourly-partial", Boolean(period.hourly_partial));
        if (current) {
            $("#geoip-current-label").text(label(current.label.length === 5 ? "current-hour" : "current-day") + " · " + current.label);
            for (const action of ["allowed", "blocked"]) {
                $("#geoip-current-" + action).text(current[action] == null ? "–" : valueFor(action, current[action]));
            }
        }
        if (!data.length) return;
        const left = 60, right = 878, top = 14, bottom = 216;
        const highest = Math.max(1, ...completed.map(row => Math.max(row.blocked || 0, row.allowed || 0)));
        const stepBase = Math.pow(10, Math.floor(Math.log10(highest / 4)));
        const step = Math.max(1, Math.ceil(highest / (4 * stepBase)) * stepBase);
        const ymax = step * 4;
        const xpos = i => left + (right-left) * i / Math.max(1, data.length - 1);
        const ypos = n => bottom - (bottom-top) * n / ymax;
        if (current) {
            const i = data.indexOf(current);
            const half = (right - left) / Math.max(1, data.length - 1) / 2;
            const start = Math.max(left, xpos(i) - half);
            const end = Math.min(right, xpos(i) + half);
            const band = svg("rect", {x:start, y:top, width:end-start, height:bottom-top, fill:"#c99a36", "fill-opacity":".12"});
            band.append(svg("title", {}, label(current.label.length === 5 ? "current-hour" : "current-day") + " · " + current.label));
            graph.append(band);
        }
        for (let n = 0; n <= 4; n++) {
            const y = ypos(n * step);
            graph.append(svg("line", {x1:left,x2:right,y1:y,y2:y,stroke:"#999","stroke-opacity":".3"}));
            graph.append(svg("text", {x:left-7,y:y+4,"text-anchor":"end","font-size":"11",fill:"currentColor"}, numbers.format(n * step)));
        }
        const spacing = Math.max(1, Math.ceil(data.length / 8));
        data.forEach((row,i) => {
            if (i % spacing === 0 || i === data.length-1) {
                graph.append(svg("text", {x:xpos(i),y:bottom+17,"text-anchor":"middle","font-size":"10",fill:"currentColor"}, row.label.length > 5 ? row.label.slice(5) : row.label));
            }
        });
        for (const [action,color] of [["allowed","var(--geoip-allowed-color)"],["blocked","var(--geoip-blocked-color)"]]) {
            if (!available(action)) continue;
            let path = "", last = false;
            completed.forEach((row,i) => {
                if (row[action] === null || row[action] === undefined) { last=false; return; }
                path += (last ? "L" : "M") + xpos(i) + "," + ypos(row[action]);
                last = true;
            });
            graph.append(svg("path",{d:path,fill:"none",stroke:color,"stroke-width":"2.2","stroke-linejoin":"round"}));
            completed.forEach((row,i) => {
                if (row[action] === null || row[action] === undefined) return;
                const point = svg("circle",{cx:xpos(i),cy:ypos(row[action]),r:data.length>60?2:3,fill:color});
                point.append(svg("title",{},row.label + " · " + label(action) + ": " + numbers.format(row[action])));
                graph.append(point);
            });
        }
    }


    function countryName(code) {
        if (code === "ZZ") {
            return label("unknown");
        }
        if (displayNames) {
            try {
                return displayNames.of(code) || code;
            } catch (e) {
                // Non-ISO alias code: show the original code.
            }
        }
        return code;
    }

    function show(id, visible) {
        $(id).toggleClass("hidden", !visible);
    }

    function sortCountries(countries, key, ascending, nameFor, hasAction, compareNames) {
        const byName = (a, b) => compareNames(nameFor(a.country), nameFor(b.country)) ||
            a.country.localeCompare(b.country);
        function value(row) {
            const total = row.allowed + row.blocked;
            if (key === "total") return total;
            if (key === "rate") return hasAction("allowed") && hasAction("blocked") && total > 0 ? row.blocked / total : null;
            return hasAction(key) ? row[key] : null;
        }
        return countries.slice().sort((a, b) => {
            if (key === "country") return (ascending ? 1 : -1) * byName(a, b);
            const av = value(a), bv = value(b);
            // Unavailable values sort last in either direction. A true zero
            // is a numeric value, not missing data. Compare unrounded rates.
            if (av === null || bv === null) return av === bv ? byName(a, b) : av === null ? 1 : -1;
            return (ascending ? av - bv : bv - av) || byName(a, b);
        });
    }

    function renderTable() {
        if (!currentPeriod) return;
        $("#geoip-table .geoip-sort").each(function () {
            const button = $(this), selected = button.data("sort") === sortKey;
            button.closest("th").attr("aria-sort", selected ? (sortAscending ? "ascending" : "descending") : "none");
            button.find(".geoip-sort-arrow").text(selected ? (sortAscending ? "▲" : "▼") : "⇅");
        });
        const body = $("#geoip-table tbody").empty();
        const rows = sortCountries(currentPeriod.countries, sortKey, sortAscending, countryName, available, countryCollator.compare);
        rows.forEach(function (item) {
            const name = countryName(item.country);
            const row = $("<tr>").data("country", item.country).toggleClass("active", item.country === mapCountry);
            row.append($("<td>").append($("<button>", {type:"button",class:"btn btn-link",style:"padding:0;text-align:left;"}).text(name === item.country ? name : name + " (" + item.country + ")").on("click", () => chooseCountry(item.country))));
            row.append($("<td>", {class:"text-right " + (item.allowed > 0 && available("allowed") ? "geoip-allowed" : "text-muted")}).text(valueFor("allowed", item.allowed)));
            row.append($("<td>", {class:"text-right " + (item.blocked > 0 && available("blocked") ? "geoip-blocked" : "text-muted")}).text(valueFor("blocked", item.blocked)));
            row.append($("<td>", {class:"text-right"}).text(numbers.format(item.blocked + item.allowed)));
            row.append($("<td>", {class:"text-right"}).text(rate(item)));
            body.append(row);
        });
    }

    function render() {
        if (!report || report.status !== "ok") {
            return;
        }
        const period = report.periods[$("#geoip-period").val()];
        if (!period || !Array.isArray(period.countries)) {
            show("#geoip-result", false);
            show("#geoip-error", true);
            return;
        }
        currentPeriod = period;
        $("#geoip-total").text(valueFor("blocked", period.blocked));
        $("#geoip-allowed").text(valueFor("allowed", period.allowed));
        $("#geoip-rate").text(rate(period));
        show("#geoip-no-pass", !available("allowed"));
        show("#geoip-no-block", !available("blocked"));
        $("#geoip-retention-note").text(label("retention") + ": " + (report.retention_days ? report.retention_days + " " + label("days") : label("unlimited")) +
            (report.retention_floor ? " · " + label("retention-floor") + " " + report.retention_floor : ""));
        $("#geoip-unknown").text(numbers.format(period.unknown));
        $("#geoip-days").text(period.checkpoint_days + " / " + period.period_days);
        $("#geoip-range").text(period.from === period.to ? period.from : period.from + " – " + period.to);
        $("#geoip-generated").text(new Date(report.generated_at).toLocaleString());
        const collected = report.last_success_at ? new Date(report.last_success_at) : null;
        $("#geoip-collected").text(collected ? collected.toLocaleString() : "–");
        show("#geoip-stale", !collected || Date.now() - collected.getTime() > 660000);
        show("#geoip-incomplete", period.checkpoint_days < period.period_days);
        show("#geoip-malformed", report.malformed_records > 0);
        renderTable();
        renderTrend(period);
        renderMap();
        show("#geoip-empty", period.countries.length === 0);
        show("#geoip-result", true);
    }

    function refresh(silent = false) {
        if (active) {
            return;
        }
        active = true;
        $("#geoip-refresh").prop("disabled", true);
        if (!silent || !report) {
            root.find("#geoip-messages .alert").addClass("hidden");
            show("#geoip-result", false);
            show("#geoip-loading", true);
        }
        $.ajax({
            url: "/api/geoipstatistics/report/summary",
            method: "GET",
            dataType: "json",
            cache: false,
            timeout: 15000
        }).done(function (data) {
            if (data && data.status === "ok" && data.periods) {
                root.find("#geoip-messages .alert").addClass("hidden");
                report = data;
                render();
            } else if (data && data.status === "unavailable") {
                show("#geoip-unavailable", true);
            } else {
                show("#geoip-error", true);
            }
        }).fail(function () {
            show("#geoip-error", true);
        }).always(function () {
            active = false;
            show("#geoip-loading", false);
            $("#geoip-refresh").prop("disabled", false);
        });
    }

    $("#geoip-period").on("change", render);
    $("#geoip-table .geoip-sort").on("click", function () {
        const key = $(this).data("sort");
        sortAscending = sortKey === key ? !sortAscending : key === "country";
        sortKey = key;
        renderTable();
    });
    $("#geoip-refresh").on("click", () => refresh());
    $("#geoip-map-metric").on("change", renderMap);
    $.ajax({url:"/ui/js/geoipstatistics/world.json",dataType:"json",cache:true,timeout:10000})
        .done(data => { if (Array.isArray(data)) mapData = data; else mapFailed = true; renderMap(); })
        .fail(() => { mapFailed = true; renderMap(); });
    window.setInterval(() => {
        if ($("#geoip-auto").prop("checked") && !document.hidden) refresh(true);
    }, 30000);
    refresh();
});
</script>
