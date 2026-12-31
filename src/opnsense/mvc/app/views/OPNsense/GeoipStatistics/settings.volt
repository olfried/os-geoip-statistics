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
            <label class="col-sm-3 control-label">{{ lang._('Logged block rules') }}</label>
            <div class="col-sm-9">
                <p class="help-block">{{ lang._('Choose the rules whose logged inbound blocked packets should be counted. Existing statistics are retained; new rules backfill retained logs.') }}</p>
                <div id="geoip-rules" style="max-height: 420px; overflow-y: auto;"></div>
                <p class="help-block">{{ lang._('Only loaded logged block rules with supported identifiers are offered. Previously selected rules remain visible even if no longer loaded.') }}</p>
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
        <span data-label="loaded">{{ lang._('Settings loaded. Select a rule and enable the collector.') }}</span>
        <span data-label="error">{{ lang._('Unable to load settings or rules.') }}</span>
        <span data-label="invalid">{{ lang._('Select 1–16 rules when enabled, and an interval of 10–300 seconds.') }}</span>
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
    function message(name, severity) {
        $("#geoip-settings-message").attr("class", "alert alert-" + severity).text(label(name));
    }
    function controls(enabled) {
        busy = !enabled;
        $("#geoip-enabled, #geoip-interval, #geoip-apply, #geoip-status, #geoip-rules input").prop("disabled", !enabled);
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
    function renderRules(candidates, selected) {
        const container = $("#geoip-rules").empty();
        const seen = new Set();
        for (const rule of candidates) {
            seen.add(rule.id);
            const input = $("<input>", {type: "checkbox", value: rule.id}).prop("checked", selected.includes(rule.id));
            const title = rule.description || rule.expression;
            const item = $("<label>").append(input, document.createTextNode(" " + title));
            if (rule.description) {
                item.append($("<div>", {class: "text-muted"}).text(rule.expression));
            }
            container.append($("<div>", {class: "checkbox"}).append(item));
        }
        for (const id of selected) {
            if (!seen.has(id)) {
                const input = $("<input>", {type: "checkbox", value: id}).prop("checked", true);
                container.append($("<div>", {class: "checkbox"}).append(
                    $("<label>").append(input, document.createTextNode(" " + id + " (" + label("not-loaded") + ")"))));
            }
        }
    }
    $.when(get("settings/get"), get("service/rules")).done(function (settings, rules) {
        const general = settings[0] && settings[0].geoipstatistics && settings[0].geoipstatistics.general;
        const data = rules[0];
        if (!general || !data || data.status !== "ok" || !Array.isArray(data.candidates)) {
            message("error", "danger");
            return;
        }
        let selected = general.rules ? String(general.rules).split(",") : [];
        if (!selected.length && Array.isArray(data.database_rules)) {
            selected = data.database_rules;
        }
        $("#geoip-enabled").prop("checked", String(general.enabled) === "1");
        $("#geoip-interval").val(general.interval || 10);
        renderRules(data.candidates, selected);
        controls(true);
        message("loaded", "info");
        refreshStatus();
    }).fail(() => message("error", "danger"));
    $("#geoip-status").on("click", refreshStatus);
    $("#geoip-apply").on("click", function () {
        if (busy) return;
        const chosen = $("#geoip-rules input:checked").map(function () { return this.value; }).get();
        const enabled = $("#geoip-enabled").prop("checked");
        const interval = Number($("#geoip-interval").val());
        if ((enabled && !chosen.length) || chosen.length > 16 || !Number.isInteger(interval) || interval < 10 || interval > 300) {
            message("invalid", "warning");
            return;
        }
        controls(false);
        message("saving", "info");
        ajaxCall(base + "settings/set", {geoipstatistics: {general: {
            enabled: enabled ? "1" : "0", rules: chosen.join(","), interval: String(interval)
        }}}, function (data, status) {
            if (status !== "success" || !data || data.result !== "saved") {
                message("save-error", "danger");
                controls(true);
                return;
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
