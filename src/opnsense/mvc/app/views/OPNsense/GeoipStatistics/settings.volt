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
                <p class="help-block">{{ lang._('The collector counts both GeoIP rules. These settings do not change firewall policy.') }}</p>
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
                    </div>
                </div>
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
        <span data-label="all-ipv4">{{ lang._('Block all IPv4 traffic') }}</span>
        <span data-label="all-ipv6">{{ lang._('Block all IPv6 traffic') }}</span>
        <span data-label="virusprot">{{ lang._('Block sources in virusprot') }}</span>
        <span data-label="tcp-source-zero">{{ lang._('Block TCP source port 0') }}</span>
        <span data-label="tcp-destination-zero">{{ lang._('Block TCP destination port 0') }}</span>
        <span data-label="https-lockout">{{ lang._('HTTPS login lockout') }}</span>
        <span data-label="ssh-lockout">{{ lang._('SSH login lockout') }}</span>
        <span data-label="unnamed">{{ lang._('Unnamed firewall rule') }}</span>
        <span data-label="confirm-retention">{{ lang._('Apply retention? Expired statistics will be permanently deleted and cannot be recovered by increasing the retention period.') }}</span>
        <span data-label="loaded">{{ lang._('Settings loaded.') }}</span>
        <span data-label="none-selected">{{ lang._('No rule detected') }}</span>
        <span data-label="configured-pair">{{ lang._('Existing rule pair is retained.') }}</span>
        <span data-label="detected-pair">{{ lang._('GeoIP rule pair detected automatically. Save and apply to use both rules.') }}</span>
        <span data-label="replacement-pair">{{ lang._('A GeoIP rule pair was detected. Saving replaces the previous collection selection; existing statistics are retained.') }}</span>
        <span data-label="no-pair">{{ lang._('No unambiguous loaded GeoIP allow/block pair found. Check the logged inbound firewall rules. The collector cannot be enabled without both rules.') }}</span>
        <span data-label="error">{{ lang._('Unable to load settings or rules.') }}</span>
        <span data-label="invalid">{{ lang._('Enter a collection interval of 10–300 seconds.') }}</span>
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
    let pair = null;
    let storedBlocks = [];
    let storedPasses = [];
    function message(name, severity) {
        $("#geoip-settings-message").attr("class", "alert alert-" + severity).text(label(name));
    }
    function controls(enabled) {
        busy = !enabled;
        $("#geoip-enabled, #geoip-interval, #geoip-retention, #geoip-apply, #geoip-status").prop("disabled", !enabled);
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
    function resolveRulePair(candidates, suggested, blocks, passes) {
        const loaded = (id, action) => candidates.some(rule => rule.id === id && rule.action === action);
        const existing = blocks.length === 1 && passes.length === 1 && blocks[0] !== passes[0] &&
            loaded(blocks[0], "block") && loaded(passes[0], "pass");
        // Preserve the explicitly configured pair, including configurations
        // whose PF syntax the conservative automatic detector cannot parse.
        if (existing) return {block: blocks[0], pass: passes[0], source: "configured-pair"};
        if (suggested && loaded(suggested.block, "block") && loaded(suggested.pass, "pass") &&
            suggested.block !== suggested.pass) {
            return {block: suggested.block, pass: suggested.pass,
                source: blocks.length || passes.length ? "replacement-pair" : "detected-pair"};
        }
        return null;
    }
    function drawPair() {
        for (const action of ["pass", "block"]) {
            const rule = pair && ruleCandidates.find(candidate => candidate.id === pair[action] && candidate.action === action);
            $("#geoip-summary-" + action).text(rule ? ruleTitle(rule) : label("none-selected"));
        }
        $("#geoip-pair-hint").text(label(pair ? pair.source : "no-pair"))
            .toggleClass("text-danger", !pair);
    }
    $.when(get("settings/get"), get("service/rules")).done(function (settings, rules) {
        const general = settings[0] && settings[0].geoipstatistics && settings[0].geoipstatistics.general;
        const data = rules[0];
        if (!general || !data || data.status !== "ok" || !Array.isArray(data.candidates)) {
            message("error", "danger");
            return;
        }
        ruleCandidates = data.candidates;
        storedBlocks = general.rules ? String(general.rules).split(",") : [];
        storedPasses = general.pass_rules ? String(general.pass_rules).split(",") : [];
        if (!storedBlocks.length && !storedPasses.length) {
            if (Array.isArray(data.database_rules)) storedBlocks = data.database_rules;
            if (Array.isArray(data.database_pass_rules)) storedPasses = data.database_pass_rules;
        }
        pair = resolveRulePair(ruleCandidates, data.suggested_pair, storedBlocks, storedPasses);
        $("#geoip-enabled").prop("checked", String(general.enabled) === "1");
        $("#geoip-interval").val(general.interval || 10);
        originalRetention = Number(general.retention || 0);
        $("#geoip-retention").val(String(originalRetention));
        drawPair();
        controls(true);
        message(pair ? "loaded" : "no-pair", pair ? "info" : "warning");
        refreshStatus();
    }).fail(() => message("error", "danger"));
    $("#geoip-status").on("click", refreshStatus);
    $("#geoip-apply").on("click", function () {
        if (busy) return;
        // If no pair is available, disabling the service retains existing IDs.
        const chosen = pair ? [pair.block] : storedBlocks;
        const passChosen = pair ? [pair.pass] : storedPasses;
        const retention = Number($("#geoip-retention").val());
        const enabled = $("#geoip-enabled").prop("checked");
        const interval = Number($("#geoip-interval").val());
        if (enabled && !pair) {
            message("no-pair", "warning");
            return;
        }
        if (!Number.isInteger(interval) || interval < 10 || interval > 300) {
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
            storedBlocks = chosen;
            storedPasses = passChosen;
            if (pair) {
                pair.source = "configured-pair";
                drawPair();
            }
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
