export const SENSOR_STATUS={valid:'範囲内のデータ',below_range:'30mm未満・残量計算には使用しません',above_range:'4500mm超過',no_bytes:'センサーから受信なし',no_good_frame:'正常な形式のデータなし',insufficient_samples:'有効な測定数が不足'};
export function diagnosticView(s){
 if(!s?.sensorStatus)return null;
 return {label:SENSOR_STATUS[s.sensorStatus]||'診断状態不明',raw:Number.isFinite(s.rawDistanceMm)?s.rawDistanceMm:null,ageSeconds:Number.isFinite(s.diagnosticAgeMs)?Math.round(s.diagnosticAgeMs/1000):null};
}
