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
            <a class="btn btn-default" href="/ui/geoipstatistics/settings">
                <i class="fa fa-cog"></i> {{ lang._('Settings') }}
            </a>
        </div>

        <div id="geoip-messages" role="status" aria-live="polite">
            <div class="alert alert-info" id="geoip-loading">{{ lang._('Loading GeoIP statistics') }}</div>
            <div class="alert alert-warning hidden" id="geoip-unavailable">{{ lang._('No statistics database is available. Start the collector first.') }}</div>
            <div class="alert alert-danger hidden" id="geoip-error">{{ lang._('Unable to read GeoIP statistics.') }}</div>
            <div class="alert alert-warning hidden" id="geoip-incomplete">{{ lang._('Not all days in the selected period have a collected log file.') }}</div>
            <div class="alert alert-warning hidden" id="geoip-stale">{{ lang._('No recent collection cycle. Check the collector settings and service.') }}</div>
            <div class="alert alert-warning hidden" id="geoip-malformed">{{ lang._('Some collected log records could not be parsed.') }}</div>
        </div>

        <div id="geoip-result" class="hidden">
            <div class="row">
                <div class="col-sm-4">
                    <div class="well well-sm">
                        <span class="text-muted">{{ lang._('Logged blocked packets') }}</span>
                        <h3 id="geoip-total" style="margin: 6px 0;">0</h3>
                    </div>
                </div>
                <div class="col-sm-4">
                    <div class="well well-sm">
                        <span class="text-muted">{{ lang._('Unknown country') }}</span>
                        <h3 id="geoip-unknown" style="margin: 6px 0;">0</h3>
                    </div>
                </div>
                <div class="col-sm-4">
                    <div class="well well-sm">
                        <span class="text-muted">{{ lang._('Days with collected logs') }}</span>
                        <h3 id="geoip-days" style="margin: 6px 0;">0</h3>
                    </div>
                </div>
            </div>
            <p class="text-muted">
                <span id="geoip-range"></span> · {{ lang._('Report generated') }}:
                <span id="geoip-generated"></span>
                · {{ lang._('Last collection') }}: <span id="geoip-collected">–</span>
            </p>
            <table class="table table-striped table-condensed" id="geoip-table">
                <thead>
                    <tr>
                        <th>{{ lang._('Country') }}</th>
                        <th class="text-right">{{ lang._('Blocked packets') }}</th>
                        <th style="width: 35%;">{{ lang._('Share') }}</th>
                    </tr>
                </thead>
                <tbody></tbody>
            </table>
            <p id="geoip-empty" class="text-muted hidden">{{ lang._('No matching records collected for this period.') }}</p>
            <p class="text-muted">
                {{ lang._('Statistics include logged packets only. Collected log files do not guarantee complete traffic coverage.') }}
            </p>
        </div>
    </div>
    <span id="geoip-unknown-label" class="hidden">{{ lang._('Unknown') }}</span>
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

    function countryName(code) {
        if (code === "ZZ") {
            return $("#geoip-unknown-label").text();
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
        $("#geoip-total").text(numbers.format(period.total));
        $("#geoip-unknown").text(numbers.format(period.unknown));
        $("#geoip-days").text(period.checkpoint_days + " / " + period.period_days);
        $("#geoip-range").text(period.from === period.to ? period.from : period.from + " – " + period.to);
        $("#geoip-generated").text(new Date(report.generated_at).toLocaleString());
        const collected = report.last_success_at ? new Date(report.last_success_at) : null;
        $("#geoip-collected").text(collected ? collected.toLocaleString() : "–");
        show("#geoip-stale", !collected || Date.now() - collected.getTime() > 660000);
        show("#geoip-incomplete", period.checkpoint_days < period.period_days);
        show("#geoip-malformed", report.malformed_records > 0);
        const body = $("#geoip-table tbody").empty();
        period.countries.forEach(function (item) {
            const ratio = period.total > 0 ? item.packets / period.total : 0;
            const share = Math.max(0, Math.min(1, ratio));
            const label = countryName(item.country);
            const row = $("<tr>");
            row.append($("<td>").text(label === item.country ? label : label + " (" + item.country + ")"));
            row.append($("<td>", {"class": "text-right"}).text(numbers.format(item.packets)));
            const shareCell = $("<td>");
            const bar = $("<div>", {"class": "progress", "style": "height: 8px; margin: 4px 0;"});
            bar.append($("<div>", {"class": "progress-bar progress-bar-danger"}).css("width", (share * 100) + "%"));
            shareCell.append($("<span>").text(percentages.format(share)), bar);
            row.append(shareCell);
            body.append(row);
        });
        show("#geoip-empty", period.countries.length === 0);
        show("#geoip-result", true);
    }

    function refresh() {
        if (active) {
            return;
        }
        active = true;
        report = null;
        $("#geoip-refresh").prop("disabled", true);
        root.find("#geoip-messages .alert").addClass("hidden");
        show("#geoip-result", false);
        show("#geoip-loading", true);
        $.ajax({
            url: "/api/geoipstatistics/report/summary",
            method: "GET",
            dataType: "json",
            cache: false,
            timeout: 15000
        }).done(function (data) {
            if (data && data.status === "ok" && data.periods) {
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
    $("#geoip-refresh").on("click", refresh);
    refresh();
});
</script>
