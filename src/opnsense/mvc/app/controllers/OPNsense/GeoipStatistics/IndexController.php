<?php

namespace OPNsense\GeoipStatistics;

use OPNsense\Base\ControllerBase;

class IndexController extends ControllerBase
{
    public function indexAction()
    {
        $this->view->pick('OPNsense/GeoipStatistics/index');
    }
}
