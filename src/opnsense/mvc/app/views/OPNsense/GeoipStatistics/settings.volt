<div class="content-box" id="geoip-settings" style="padding: 15px;">
    <p><a href="/ui/geoipstatistics"><i class="fa fa-arrow-left"></i> {{ lang._('GeoIP Statistics') }}</a></p>
    <div id="geoip-settings-message" class="alert alert-info" role="status" aria-live="polite">{{ lang._('Loading settings') }}</div>
    <div class="form-horizontal">
        <div class="form-group">
            <label for="geoip-enabled" class="col-sm-3 control-label">{{ lang._('Enable collector') }}</label>
            <div class="col-sm-9"><div class="checkbox"><input type="checkbox" id="geoip-enabled" disabled></div></div>
        </div>
        <div class="form-group">
            <label for="geoip-interval" class="col-sm-3 control-label">{{ lang._('Collection interval (seconds)') }}</label>
            <div class="col-sm-3"><input type="number" id="geoip-interval" class="form-control" min="10" max="300" step="1" value="10" disabled></div>
        </div>
        <div class="form-group">
            <label for="geoip-retention" class="col-sm-3 control-label">{{ lang._('Statistics retention') }}</label>
            <div class="col-sm-9">
                <select id="geoip-retention" class="form-control" style="max-width: 260px;" disabled>
                    <option value="0">{{ lang._('Keep indefinitely') }}</option>
                    <option value="7">7 {{ lang._('days') }}</option>
                    <option value="30">30 {{ lang._('days') }}</option>
                    <option value="90">90 {{ lang._('days') }}</option>
                    <option value="180">180 {{ lang._('days') }}</option>
                    <option value="365">365 {{ lang._('days') }}</option>
                    <option value="730">730 {{ lang._('days') }}</option>
                </select>
                <p class="help-block">{{ lang._('Expired statistics are permanently deleted. Firewall log files are never deleted or changed. Default: keep indefinitely.') }}</p>
            </div>
        </div>
        <div class="form-group">
            <label class="col-sm-3 control-label">{{ lang._('Traffic statistics') }}</label>
            <div class="col-sm-9">
                <p class="help-block">{{ lang._('Count the matching allow and block rules to compare logged GeoIP traffic. This does not change firewall policy.') }}</p>
                <div class="panel panel-default" style="margin-bottom: 10px;">
                    <div class="panel-body" style="padding: 12px 15px;">
                        <div style="display: flex; flex-wrap: wrap; align-items: baseline; gap: 5px 16px; margin-bottom: 9px;">
                            <strong style="min-width: 130px;"><i class="fa fa-check text-success"></i> {{ lang._('Allowed traffic') }}</strong>
                            <span id="geoip-summary-pass">–</span>
                        </div>
                        <div style="display: flex; flex-wrap: wrap; align-items: baseline; gap: 5px 16px;">
                            <strong style="min-width: 130px;"><i class="fa fa-ban text-danger"></i> {{ lang._('Blocked traffic') }}</strong>
                            <span id="geoip-summary-block">–</span>
                        </div>
                        <p class="help-block" id="geoip-pair-hint" style="margin: 8px 0 0;"></p>
                        <div id="geoip-suggestion" class="hidden" style="margin-top: 12px;">
                            <p id="geoip-suggestion-text" class="text-muted"></p>
                            <button type="button" class="btn btn-default btn-sm" id="geoip-recommend" disabled>{{ lang._('Use suggested GeoIP pair') }}</button>
                        </div>
                    </div>
                </div>
                <details id="geoip-advanced-rules" style="padding: 6px 0;">
                    <summary style="cursor: pointer;">{{ lang._('Advanced: change rule selection') }}</summary>
                    <div style="padding-top: 8px;">
                        <h4><i class="fa fa-check text-success"></i> {{ lang._('Allowed traffic') }}</h4>
                        <div id="geoip-pass-rules" class="geoip-rule-list" style="max-height: 320px; overflow-y: auto;"></div>
                        <h4><i class="fa fa-ban text-danger"></i> {{ lang._('Blocked traffic') }}</h4>
                        <div id="geoip-block-rules" class="geoip-rule-list" style="max-height: 320px; overflow-y: auto;"></div>
                        <p class="help-block">{{ lang._('Select up to 16 logged inbound rules. Previously selected rules remain visible even if no longer loaded. Newly selected rules backfill retained logs.') }}</p>
                    </div>
                </details>
            </div>
        </div>
        <div class="form-group">
            <label class="col-sm-3 control-label">{{ lang._('Collector status') }}</label>
            <div class="col-sm-9"><p id="geoip-state" class="form-control-static">–</p></div>
        </div>
        <div class="form-group">
            <div class="col-sm-offset-3 col-sm-9">
                <button class="btn btn-primary" type="button" id="geoip-apply" disabled>{{ lang._('Save and apply') }}</button>
                <button class="btn btn-default" type="button" id="geoip-status" disabled>{{ lang._('Refresh status') }}</button>
            </div>
        </div>
    </div>
    <div class="hidden" id="geoip-settings-labels">
        <span data-label="running">{{ lang._('Running') }}</span>
        <span data-label="stopped">{{ lang._('Stopped') }}</span>
        <span data-label="disabled">{{ lang._('Disabled') }}</span>
        <span data-label="not-loaded">{{ lang._('Not currently loaded') }}</span>
        <span data-label="all-ipv4">{{ lang._('Block all IPv4 traffic') }}</span>
        <span data-label="all-ipv6">{{ lang._('Block all IPv6 traffic') }}</span>
        <span data-label="virusprot">{{ lang._('Block sources in virusprot') }}</span>
        <span data-label="tcp-source-zero">{{ lang._('Block TCP source port 0') }}</span>
        <span data-label="tcp-destination-zero">{{ lang._('Block TCP destination port 0') }}</span>
        <span data-label="https-lockout">{{ lang._('HTTPS login lockout') }}</span>
        <span data-label="ssh-lockout">{{ lang._('SSH login lockout') }}</span>
        <span data-label="unnamed">{{ lang._('Unnamed firewall rule') }}</span>
        <span data-label="details">{{ lang._('Technical PF rule') }}</span>
        <span data-label="no-rules">{{ lang._('No matching logged rules found.') }}</span>
        <span data-label="confirm-retention">{{ lang._('Apply retention? Expired statistics will be permanently deleted and cannot be recovered by increasing the retention period.') }}</span>
        <span data-label="loaded">{{ lang._('Settings loaded.') }}</span>
        <span data-label="none-selected">{{ lang._('No rule selected') }}</span>
        <span data-label="both-recommended">{{ lang._('Select both traffic types for a meaningful block rate. Block-only or allow-only reporting is also possible.') }}</span>
        <span data-label="suggestion">{{ lang._('Suggested GeoIP rule pair (replaces the current reporting selection)') }}</span>
        <span data-label="review-suggestion">{{ lang._('Suggested rules selected. Review and save to apply.') }}</span>
        <span data-label="error">{{ lang._('Unable to load settings or rules.') }}</span>
        <span data-label="invalid">{{ lang._('Select up to 16 rules (at least one when enabled) and an interval of 10–300 seconds.') }}</span>
        <span data-label="saving">{{ lang._('Saving settings and applying collector configuration…') }}</span>
        <span data-label="save-error">{{ lang._('Settings could not be saved.') }}</span>
        <span data-label="apply-error">{{ lang._('Settings were saved, but the collector could not be applied. Check the system log.') }}</span>
        <span data-label="saved">{{ lang._('Settings applied. The first collection may take a little while.') }}</span>
        <span data-label="status-error">{{ lang._('Collector status unavailable.') }}</span>
    </div>
</div>

<script>
$(function () {
    "use strict";
    const base = "/api/geoipstatistics/";
    const label = (name) => $("#geoip-settings-labels [data-label='" + name + "']").text();
    let busy = true;
    let originalRetention = 0;
    let ruleCandidates = [];
    let suggestedPair = null;
    function message(name, severity) {
        $("#geoip-settings-message").attr("class", "alert alert-" + severity).text(label(name));
    }
    function controls(enabled) {
        busy = !enabled;
        $("#geoip-enabled, #geoip-interval, #geoip-retention, #geoip-apply, #geoip-status, #geoip-recommend, .geoip-rule-list input").prop("disabled", !enabled);
    }
    function showState(data) {
        $("#geoip-state").text(!data || data.status !== "ok" ? label("status-error") :
            label(data.running ? "running" : (data.enabled ? "stopped" : "disabled")));
    }
    function get(path) {
        return $.ajax({url: base + path, method: "GET", dataType: "json", cache: false, timeout: 20000});
    }
    function refreshStatus() {
        get("service/status").done(showState).fail(() => showState(null));
    }
    // The backend/framework can HTML-escape text. Decode one layer only,
    // then insert through textContent/jQuery.text(), never as HTML.
    function plain(value) {
        const entities = {"&lt;": "<", "&gt;": ">", "&amp;": "&", "&quot;": '"', "&#039;": "'", "&#39;": "'", "&#34;": '"', "&#60;": "<", "&#62;": ">", "&#38;": "&", "&apos;": "'"};
        return String(value || "").replace(/&(?:lt|gt|amp|quot|apos|#039|#39|#34|#60|#62|#38);/g, (entity) => entities[entity]);
    }
    function ruleTitle(rule) {
        return plain(rule.description) || label(rule.kind || "unnamed") || label("unnamed");
    }
    function renderRules(containerId, candidates, selected) {
        const container = $(containerId).empty();
        const seen = new Set();
        const sorted = candidates.slice().sort((a, b) => Number(Boolean(b.description)) - Number(Boolean(a.description)) ||
            plain(a.description || a.summary).localeCompare(plain(b.description || b.summary)));
        for (const rule of sorted) {
            seen.add(rule.id);
            const input = $("<input>", {type: "checkbox", value: rule.id}).prop("checked", selected.includes(rule.id));
            const title = ruleTitle(rule);
            const item = $("<label>").append(input, $("<strong>").text(" " + title));
            const conditions = $("<div>", {class: "text-muted", style: "padding-left: 20px; overflow-wrap: anywhere;"}).text(plain(rule.summary));
            const details = $("<details>", {style: "margin: 2px 0 6px 20px;"}).append(
                $("<summary>", {class: "text-muted"}).text(label("details")),
                $("<code>", {style: "white-space: normal; overflow-wrap: anywhere;"}).text(plain(rule.expression))
            );
            const row = $("<div>", {class: "checkbox", style: "padding-bottom: 5px; border-bottom: 1px solid rgba(128,128,128,.18);"}).append(item);
            if (!rule.description && rule.kind === "unnamed") row.append(conditions);
            container.append(row.append(details));
        }
        for (const id of selected) {
            if (!seen.has(id)) {
                const input = $("<input>", {type: "checkbox", value: id}).prop("checked", true);
                container.append($("<div>", {class: "checkbox"}).append(
                    $("<label>").append(input, document.createTextNode(" " + label("not-loaded") + " (" + id + ")"))));
            }
        }
        if (!container.children().length) container.append($("<p>", {class: "text-muted"}).text(label("no-rules")));
    }
    function selectedRules(action) {
        return $("#geoip-" + action + "-rules input:checked").map(function () { return this.value; }).get();
    }
    function selectedName(id, action) {
        const rule = ruleCandidates.find(candidate => candidate.id === id && candidate.action === action);
        return rule ? ruleTitle(rule) : label("not-loaded") + " (" + id + ")";
    }
    function drawSelection() {
        const blocks = selectedRules("block"), passes = selectedRules("pass");
        for (const [action, ids] of [["pass", passes], ["block", blocks]]) {
            const target = $("#geoip-summary-" + action).empty();
            if (!ids.length) target.append($("<span>", {class:"text-muted"}).text(label("none-selected")));
            else ids.forEach((id, i) => {
                if (i) target.append(document.createElement("br"));
                target.append($("<span>").text(selectedName(id, action)));
            });
        }
        $("#geoip-pair-hint").text(!blocks.length || !passes.length ? label("both-recommended") : "");
        const matches = suggestedPair && blocks.length === 1 && passes.length === 1 && blocks[0] === suggestedPair.block && passes[0] === suggestedPair.pass;
        $("#geoip-suggestion").toggleClass("hidden", !suggestedPair || matches);
        if (suggestedPair) {
            $("#geoip-suggestion-text").text(label("suggestion") + ": " + selectedName(suggestedPair.pass, "pass") + " / " + selectedName(suggestedPair.block, "block"));
        }
    }
    $.when(get("settings/get"), get("service/rules")).done(function (settings, rules) {
        const general = settings[0] && settings[0].geoipstatistics && settings[0].geoipstatistics.general;
        const data = rules[0];
        if (!general || !data || data.status !== "ok" || !Array.isArray(data.candidates)) {
            message("error", "danger");
            return;
        }
        ruleCandidates = data.candidates;
        const proposed = data.suggested_pair;
        suggestedPair = proposed && ruleCandidates.some(r => r.action === "block" && r.id === proposed.block) &&
            ruleCandidates.some(r => r.action === "pass" && r.id === proposed.pass) ? proposed : null;
        let selected = general.rules ? String(general.rules).split(",") : [];
        let passSelected = general.pass_rules ? String(general.pass_rules).split(",") : [];
        if (!selected.length && !passSelected.length) {
            if (Array.isArray(data.database_rules)) selected = data.database_rules;
            if (Array.isArray(data.database_pass_rules)) passSelected = data.database_pass_rules;
        }
        $("#geoip-enabled").prop("checked", String(general.enabled) === "1");
        $("#geoip-interval").val(general.interval || 10);
        originalRetention = Number(general.retention || 0);
        $("#geoip-retention").val(String(originalRetention));
        renderRules("#geoip-block-rules", data.candidates.filter(rule => rule.action === "block"), selected);
        renderRules("#geoip-pass-rules", data.candidates.filter(rule => rule.action === "pass"), passSelected);
        drawSelection();
        if (!selected.length && !passSelected.length && !suggestedPair) $("#geoip-advanced-rules").prop("open", true);
        controls(true);
        message("loaded", "info");
        refreshStatus();
    }).fail(() => message("error", "danger"));
    $(".geoip-rule-list").on("change", "input", drawSelection);
    $("#geoip-recommend").on("click", function () {
        if (busy || !suggestedPair) return;
        for (const action of ["pass", "block"]) {
            $("#geoip-" + action + "-rules input").each(function () {
                this.checked = this.value === suggestedPair[action];
            });
        }
        drawSelection();
        message("review-suggestion", "info");
    });
    $("#geoip-status").on("click", refreshStatus);
    $("#geoip-apply").on("click", function () {
        if (busy) return;
        const chosen = selectedRules("block");
        const passChosen = selectedRules("pass");
        const count = chosen.length + passChosen.length;
        const retention = Number($("#geoip-retention").val());
        const enabled = $("#geoip-enabled").prop("checked");
        const interval = Number($("#geoip-interval").val());
        if ((enabled && !count) || count > 16 || !Number.isInteger(interval) || interval < 10 || interval > 300) {
            message("invalid", "warning");
            return;
        }
        if (retention && (originalRetention === 0 || retention < originalRetention) && !window.confirm(label("confirm-retention"))) return;
        controls(false);
        message("saving", "info");
        ajaxCall(base + "settings/set", {geoipstatistics: {general: {
            enabled: enabled ? "1" : "0", rules: chosen.join(","), pass_rules: passChosen.join(","), retention: String(retention), interval: String(interval)
        }}}, function (data, status) {
            if (status !== "success" || !data || data.result !== "saved") {
                message("save-error", "danger");
                controls(true);
                return;
            }
            originalRetention = retention;
            ajaxCall(base + "service/apply", {}, function (result, applyStatus) {
                if (applyStatus === "success" && result && result.status === "ok") {
                    message("saved", "success");
                    showState(result);
                } else {
                    message("apply-error", "danger");
                    refreshStatus();
                }
                controls(true);
            });
        });
    });
});
</script>
