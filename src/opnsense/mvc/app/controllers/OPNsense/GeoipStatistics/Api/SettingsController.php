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
        if ((string)$general->enabled === '1' && (string)$general->rules === '') {
            throw new UserException(gettext('Select at least one logged block rule.'));
        }
    }
}
