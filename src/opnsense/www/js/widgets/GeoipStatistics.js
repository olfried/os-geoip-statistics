// Copyright (c) 2026, olfried
// SPDX-License-Identifier: BSD-2-Clause

export default class GeoipStatistics extends BaseWidget {
    constructor(config) {
        super(config);
        this.configurable = true;
        this.tickTimeout = 30;
        this.numbers = new Intl.NumberFormat();
        this.percentages = new Intl.NumberFormat(undefined, {style: 'percent', maximumFractionDigits: 1});
        try {
            this.names = new Intl.DisplayNames([navigator.language], {type: 'region'});
        } catch (e) {
            this.names = null;
        }
    }

    getGridOptions() {
        // The dashboard grid uses pixel-height cells. A saved empty widget
        // may otherwise retain a height that clips the recovered table.
        return {minW: 3, minH: 360, sizeToContent: true};
    }

    getMarkup() {
        this.contentId = 'geoip-statistics-content-' + this.id;
        return $('<div>', {id: this.contentId}).css({padding: '3px 4px', width: '100%'}).append(
            $('<div>', {class: 'text-muted'}).text(this.translations.loading)
        );
    }

    async onMarkupRendered() {
        // The dashboard serializes getMarkup() to HTML and mounts a new DOM
        // node. Resolve that mounted node rather than keeping a detached one.
        const element = document.getElementById(this.contentId);
        if (!element) {
            throw new Error('GeoIP statistics widget container is missing');
        }
        this.content = $(element);
    }

    async getWidgetOptions() {
        return {
            ranking: {
                title: this.translations.rankby,
                type: 'select',
                default: 'blocked',
                options: [
                    {value: 'blocked', label: this.translations.blocked},
                    {value: 'allowed', label: this.translations.allowed},
                    {value: 'total', label: this.translations.total}
                ]
            }
        };
    }

    countryName(code) {
        if (code === 'ZZ') return this.translations.unknown;
        try {
            return this.names?.of(code) || code;
        } catch (e) {
            return code;
        }
    }

    static trafficStyle(action) {
        const colors = {
            allowed: ['#2066a6', '#89c4ff'],
            blocked: ['#b91c1c', '#ff9494']
        };
        const pair = colors[action];
        return pair ? 'color:' + pair[0] + ';color:light-dark(' + pair.join(',') + ');' : '';
    }

    static topCountries(rows, ranking, limit = 5) {
        const value = row => ranking === 'total' ? row.allowed + row.blocked : row[ranking];
        return rows.filter(row => value(row) > 0).sort((a, b) =>
            value(b) - value(a) || a.country.localeCompare(b.country)).slice(0, limit);
    }

    async onWidgetTick() {
        try {
            const report = await this.ajaxCall('/api/geoipstatistics/report/widget');
            const config = await this.getWidgetConfig();
            this.renderReport(report, config.ranking);
        } catch (e) {
            this.content.empty().append($('<div>', {class: 'text-danger'}).text(this.translations.error));
        }
    }

    renderReport(report, ranking) {
        const t = this.translations;
        this.content.empty();
        const today = report?.periods?.today;
        if (report?.status !== 'ok' || !today || !Array.isArray(today.countries)) {
            const unavailable = report?.status === 'unavailable';
            this.content.append($('<div>', {class: unavailable ? 'text-muted' : 'text-danger'}).text(unavailable ? t.unavailable : t.error));
            return;
        }

        const allowed = Array.isArray(report.pass_rules) && report.pass_rules.length > 0;
        const blocked = Array.isArray(report.rules) && report.rules.length > 0;
        const total = today.allowed + today.blocked;
        const number = (n, visible = true) => visible && today.checkpoint_days > 0 ? this.numbers.format(n) : '–';
        const rate = allowed && blocked && total > 0 && today.checkpoint_days > 0 ?
            this.percentages.format(today.blocked / total) : '–';

        this.content.append($('<div>', {class: 'text-muted'}).text(t.today + ' · ' + today.from));
        const totals = $('<div>').css({display: 'grid', gridTemplateColumns: 'repeat(3,minmax(0,1fr))', gap: '6px', margin: '6px 0 12px'});
        for (const [label, value, action] of [
            [t.allowed, number(today.allowed, allowed), allowed && today.allowed > 0 ? 'allowed' : ''],
            [t.blocked, number(today.blocked, blocked), blocked && today.blocked > 0 ? 'blocked' : ''],
            [t.blockrate, rate, '']
        ]) {
            totals.append($('<div>').css({textAlign: 'center', minWidth: '0'}).append(
                $('<div>', {class: 'text-muted'}).text(label),
                $('<strong>', {style: GeoipStatistics.trafficStyle(action)}).css({fontSize: '1.2em', overflowWrap: 'anywhere'}).text(value)
            ));
        }
        this.content.append(totals);

        let metric = ['allowed', 'blocked', 'total'].includes(ranking) ? ranking : 'blocked';
        // Never order by an action for which logging is not configured.
        if (metric === 'blocked' && !blocked) metric = allowed ? 'allowed' : 'total';
        if (metric === 'allowed' && !allowed) metric = blocked ? 'blocked' : 'total';
        const headings = {blocked: t.topblocked, allowed: t.topallowed, total: t.toptotal};
        if (today.checkpoint_days === 0) {
            this.content.append($('<p>', {class: 'text-warning'}).text(t.coverage));
        } else {
            this.content.append($('<strong>').text(headings[metric]));
            const rows = GeoipStatistics.topCountries(today.countries, metric);
            if (!rows.length) {
                this.content.append($('<p>', {class: 'text-muted'}).text(t.empty));
            } else {
                const table = $('<table>', {class: 'table table-condensed table-striped'}).css({marginBottom: '6px', width: '100%', tableLayout: 'fixed'});
                const clipped = {whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis'};
                const headers = $('<tr>').append($('<th>', {scope: 'col', class: 'text-left'}).css({...clipped, width: '43%'}).attr('title', t.country).text(t.country),
                    $('<th>', {scope: 'col', class: 'text-right'}).css(clipped).attr('title', t.allowed).text(t.allowed),
                    $('<th>', {scope: 'col', class: 'text-right'}).css(clipped).attr('title', t.blocked).text(t.blocked));
                table.append($('<thead>').append(headers));
                const body = $('<tbody>');
                for (const row of rows) {
                    const country = this.countryName(row.country);
                    const trafficCell = (action, visible) => {
                        const value = number(row[action], visible);
                        const positive = visible && row[action] > 0;
                        return $('<td>', {class: 'text-right' + (positive ? '' : ' text-muted'),
                            style: positive ? GeoipStatistics.trafficStyle(action) : ''})
                            .css(clipped).attr('title', value).text(value);
                    };
                    body.append($('<tr>').append(
                        $('<td>', {class: 'text-left'}).css(clipped).attr('title', country + ' (' + row.country + ')').text(country),
                        trafficCell('allowed', allowed),
                        trafficCell('blocked', blocked)
                    ));
                }
                table.append(body);
                this.content.append(table);
            }
        }

        const timestamp = Date.parse(report.last_success_at || '');
        const generated = Date.parse(report.generated_at || '');
        if (!Number.isFinite(timestamp) || !Number.isFinite(generated) || generated - timestamp > 660000) {
            this.content.append($('<div>', {class: 'text-warning'}).text(t.stale));
        }
        this.content.append($('<div>', {class: 'text-muted'}).text(t.lastcollection + ': ' +
            (Number.isFinite(timestamp) ? new Date(timestamp).toLocaleString() : '–')));
    }
}
