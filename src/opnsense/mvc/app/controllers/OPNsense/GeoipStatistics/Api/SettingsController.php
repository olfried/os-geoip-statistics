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
        $blockCount = $block === '' ? 0 : count(explode(',', $block));
        $passCount = $pass === '' ? 0 : count(explode(',', $pass));
        if ($blockCount + $passCount > 16 || ((string)$general->enabled === '1' &&
            ($blockCount !== 1 || $passCount !== 1 || $block === $pass))) {
            throw new UserException(gettext('An enabled collector requires one GeoIP allow rule and one block rule.'));
        }
        if (!in_array((string)$general->retention, ['0', '7', '30', '90', '180', '365', '730'], true)) {
            throw new UserException(gettext('Invalid retention period.'));
        }
    }
}
