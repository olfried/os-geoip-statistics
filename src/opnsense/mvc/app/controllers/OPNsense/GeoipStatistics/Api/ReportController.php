<?php

namespace OPNsense\GeoipStatistics\Api;

use OPNsense\Base\ApiControllerBase;
use OPNsense\Core\Backend;

class ReportController extends ApiControllerBase
{
    public function summaryAction()
    {
        return $this->readReport('geoipstatistics report');
    }

    public function widgetAction()
    {
        return $this->readReport('geoipstatistics widget');
    }

    private function readReport($command)
    {
        // Read-only, fixed command: no request values are sent to configd.
        if (!$this->request->isGet()) {
            return ['status' => 'error'];
        }
        try {
            $result = json_decode(trim((new Backend())->configdRun($command)), true);
            if (is_array($result) && in_array($result['status'] ?? '', ['ok', 'unavailable', 'error'], true)) {
                return $result;
            }
        } catch (\Throwable $e) {
            // Do not leak backend exceptions into the response.
        }
        return ['status' => 'error'];
    }
}
