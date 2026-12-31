<?php

function geoipstatistics_services()
{
    $settings = new \OPNsense\GeoipStatistics\GeoipStatistics();
    if ((string)$settings->general->enabled !== '1') {
        return [];
    }
    return [[
        'name' => 'geoipstatistics',
        'description' => gettext('GeoIP Statistics Collector'),
        'pidfile' => '/var/run/geoipstatistics.pid',
        'configd' => [
            'start' => ['geoipstatistics start'],
            'stop' => ['geoipstatistics stop'],
            'restart' => ['geoipstatistics restart']
        ]
    ]];
}
