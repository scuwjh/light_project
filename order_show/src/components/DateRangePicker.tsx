import React, { useState, useRef, useEffect } from 'react';
import DatePicker from 'react-datepicker';
import { Calendar, ChevronDown, X } from 'lucide-react';
import dayjs from 'dayjs';
import 'react-datepicker/dist/react-datepicker.css';
import './DateRangePicker.css';

interface DateRangePickerProps {
  label?: string;
  startDate: Date | null;
  endDate: Date | null;
  onChange: (start: Date | null, end: Date | null) => void;
  placeholder?: string;
  className?: string;
}

const RADIUS = 'rounded-lg';
const TRANSITION = 'transition-all duration-200 ease-out';

export const DateRangePicker: React.FC<DateRangePickerProps> = ({
  label,
  startDate,
  endDate,
  onChange,
  placeholder = '选择日期范围',
  className = '',
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const [tempStart, setTempStart] = useState<Date | null>(startDate);
  const [tempEnd, setTempEnd] = useState<Date | null>(endDate);
  const wrapperRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setTempStart(startDate);
    setTempEnd(endDate);
  }, [startDate, endDate]);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node)) {
        // 失去焦点时自动确认
        onChange(tempStart, tempEnd);
        setIsOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, [tempStart, tempEnd, onChange]);

  const handleApply = () => {
    onChange(tempStart, tempEnd);
    setIsOpen(false);
  };

  const handleClear = () => {
    setTempStart(null);
    setTempEnd(null);
    onChange(null, null);
  };

  const handleCancel = () => {
    setTempStart(startDate);
    setTempEnd(endDate);
    setIsOpen(false);
  };

  const handleQuickSelect = (days: number) => {
    const end = dayjs().toDate();
    const start = dayjs().subtract(days - 1, 'day').startOf('day').toDate();
    setTempStart(start);
    setTempEnd(end);
    // 快捷选择后直接应用
    onChange(start, end);
    setIsOpen(false);
  };

  const formatDate = (date: Date | null) => {
    if (!date) return '';
    return dayjs(date).format('YYYY-MM-DD HH:mm');
  };

  const displayText = startDate && endDate
    ? `${formatDate(startDate)} ~ ${formatDate(endDate)}`
    : startDate
    ? `${formatDate(startDate)} ~ 选择结束日期`
    : '选择日期范围';

  const QuickSelectButton: React.FC<{ label: string; days: number }> = ({ label, days }) => (
    <button
      type="button"
      onClick={() => handleQuickSelect(days)}
      className="px-3 py-1 text-xs font-medium rounded-md bg-gray-100 hover:bg-blue-100 text-gray-600 hover:text-blue-600 transition-colors dark:bg-slate-800 dark:hover:bg-blue-900/40 dark:text-slate-400 dark:hover:text-blue-300"
    >
      {label}
    </button>
  );

  return (
    <div className={`flex flex-col gap-2 w-full ${className}`} ref={wrapperRef}>
      {label && (
        <label className="text-sm font-semibold text-gray-500 uppercase tracking-wide transition-colors dark:text-slate-400">
          {label}
        </label>
      )}

      <div className="relative">
        <button
          type="button"
          onClick={() => setIsOpen(!isOpen)}
          className={`w-full p-2 text-left font-medium ${RADIUS} flex justify-between items-center outline-none border-2 ${TRANSITION}
            ${isOpen ? 'bg-white border-blue-500 dark:bg-slate-800 dark:border-blue-400' : 'bg-gray-100 border-transparent hover:bg-gray-200 text-gray-900 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800'}
          `}
        >
          <div className="flex items-center gap-2 flex-1 min-w-0">
            <Calendar className="w-5 h-5 text-gray-400 shrink-0" />
            <span className={`truncate ${!startDate || !endDate ? 'text-gray-400' : ''}`}>
              {displayText}
            </span>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            {(startDate || endDate) && (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  handleClear();
                }}
                className="p-1 rounded hover:bg-gray-200 dark:hover:bg-slate-700"
              >
                <X className="w-4 h-4 text-gray-400 hover:text-gray-600 dark:text-slate-500 dark:hover:text-slate-300" />
              </button>
            )}
            <ChevronDown className={`w-5 h-5 text-gray-500 transition-transform duration-300 ${isOpen ? 'rotate-180 text-blue-500 dark:text-blue-400' : 'dark:text-slate-500'}`} />
          </div>
        </button>

        {isOpen && (
          <div className="absolute z-50 top-[calc(100%+8px)] left-0 bg-white border-2 border-gray-100 rounded-xl p-4 shadow-lg dark:bg-slate-900 dark:border-slate-800">
            {/* 快捷选择 */}
            <div className="flex flex-wrap gap-2 mb-4 pb-3 border-b border-gray-100 dark:border-slate-800">
              <span className="text-xs text-gray-400 uppercase tracking-wide self-center mr-1">快捷:</span>
              <QuickSelectButton label="最近1天" days={1} />
              <QuickSelectButton label="最近3天" days={3} />
              <QuickSelectButton label="最近7天" days={7} />
              <QuickSelectButton label="最近30天" days={30} />
            </div>

            {/* 真正的日期范围选择器 - 单个日历 */}
            <div className="dark-mode-wrapper">
              <DatePicker
                selected={tempStart}
                onChange={(dates) => {
                  const [start, end] = dates as [Date | null, Date | null];
                  setTempStart(start);
                  setTempEnd(end);
                }}
                selectsRange
                startDate={tempStart}
                endDate={tempEnd}
                showTimeSelect
                timeFormat="HH:mm"
                timeIntervals={15}
                dateFormat="yyyy-MM-dd HH:mm"
                placeholderText="点击开始日期，再点击结束日期"
                className="datepicker-input datepicker-range"
                calendarClassName="datepicker-calendar"
                monthsShown={1}
                shouldCloseOnSelect={false}
              />
            </div>

            {/* 操作按钮 */}
            <div className="flex justify-end gap-2 mt-4 pt-3 border-t border-gray-100 dark:border-slate-800">
              <button
                type="button"
                onClick={handleCancel}
                className="px-4 py-2 text-sm font-medium text-gray-500 hover:text-gray-700 dark:text-slate-400 dark:hover:text-slate-200 transition-colors"
              >
                取消
              </button>
              <button
                type="button"
                onClick={handleApply}
                className="px-4 py-2 text-sm font-medium bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-colors dark:bg-blue-600 dark:hover:bg-blue-500"
              >
                确定
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
