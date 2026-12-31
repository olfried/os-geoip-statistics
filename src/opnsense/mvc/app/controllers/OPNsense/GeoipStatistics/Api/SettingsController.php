<?php

namespace OPNsense\GeoipStatistics\Api;

use OPNsense\Base\ApiMutableModelControllerBase;
use OPNsense\Base\UserException;

class SettingsController extends ApiMutableModelControllerBase
{
    protected static $internalModelClass = 'OPNsense\GeoipStatistics\GeoipStatistics';
    protected static $internalModelName = 'geoipstatistics';

    protected function setActionHook()
    {
        $general = $this->getModel()->general;
        $block = (string)$general->rules;
        $pass = (string)$general->pass_rules;
        $count = ($block === '' ? 0 : count(explode(',', $block))) +
            ($pass === '' ? 0 : count(explode(',', $pass)));
        if ($count > 16 || ((string)$general->enabled === '1' && $count === 0)) {
            throw new UserException(gettext('Select 1–16 logged rules when enabled.'));
        }
        if (!in_array((string)$general->retention, ['0', '7', '30', '90', '180', '365', '730'], true)) {
            throw new UserException(gettext('Invalid retention period.'));
        }
    }
}
