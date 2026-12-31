<?php

namespace OPNsense\GeoipStatistics\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class ServiceController extends ApiControllerBase
{
    private function executeFixed($action)
    {
        // Only these literal actions are reachable; no request parameters are
        // ever interpolated into a command or passed to the shell.
        if (!in_array($action, ['rules', 'status', 'apply'], true)) {
            return ['status' => 'error'];
        }
        try {
            $result = json_decode(trim((new Backend())->configdRun('geoipstatistics ' . $action)), true);
            if (is_array($result) && in_array($result['status'] ?? '', ['ok', 'error'], true)) {
                return $result;
            }
        } catch (\Throwable $e) {
            // Do not leak local configuration or backend errors.
        }
        return ['status' => 'error'];
    }

    public function rulesAction()
    {
        return $this->request->isGet() ? $this->executeFixed('rules') : ['status' => 'error'];
    }

    public function statusAction()
    {
        return $this->request->isGet() ? $this->executeFixed('status') : ['status' => 'error'];
    }

    public function applyAction()
    {
        return $this->request->isPost() ? $this->executeFixed('apply') : ['status' => 'error'];
    }
}
