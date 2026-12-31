<?php

namespace OPNsense\GeoipStatistics;

use OPNsense\Base\ControllerBase;

class SettingsController extends ControllerBase
{
    public function indexAction()
    {
        $this->view->pick('OPNsense/GeoipStatistics/settings');
    }
}
