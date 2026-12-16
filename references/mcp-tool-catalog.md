# MT5 内置 MCP 工具目录（build 6380 取证）

来源：terminal64.exe 字符串表（UTF-8，`\x00` 分隔）。★ = 参数名/字段名，非工具。
权威清单需带 token 调 `tools/list`。

## 图表 chart_
chart_open、chart_close、chart_navigate、chart_set_symbol_period、chart_apply_template、chart_save_template、chart_delete_template、chart_add_indicator、chart_remove_indicator、chart_get_indicator_state、chart_add_expert、chart_remove_expert、chart_add_script、chart_object_create、chart_object_update、chart_object_delete、chart_object_get、chart_objects_list、chart_save_screenshot、chart_get_properties、chart_set_properties
★ chart_id、template_filename、indicator_name、indicator_type、expert_path、expert_parameters、script_path

## 交易 trade_
trade_check_market_order、trade_check_pending_order、trade_order_calc_margin、trade_order_calc_profit、trade_send_market_order、trade_send_pending_order、trade_modify_sl_tp、trade_close_single_position、trade_close_by_position、trade_delete_order
★ order_ticket、position_ticket、position_ticket_by
注意：前四个是算账/预检，后六个是真实下单与改单——权限开关不开等于全关。

## 行情 / 终端
market_book_get、market_book_subscribe、market_book_unsubscribe、terminal_get_info、session_info_update

## 预警 alerts_
alerts_create、alerts_update、alerts_delete、alerts_list、alerts_set_enabled
说明：alerts_set_enabled 只切启停，不重建；已触发次数与上次触发时间保留。

## 新闻 / 财经日历
get_news_list、economic_calendar_list_countries、economic_calendar_list_values

## 回测 tester_
tester_run_backtest、tester_run_optimization、tester_get_status、tester_get_report、tester_get_configuration、tester_wait、tester_stop、tester_list_result_windows、tester_close_result_window、tester_prepare_config、tester_prepare_inputs

## 工作区 / 文件 / 编译（MetaEditor 侧为主）
get_workspace_info、find_files_by_glob、data_store_directory、data_version、mql5_folder、compile / compiler_mql5 系列、profile_list / profile_add / profile_apply / profile_delete、services_list / service_start / service_stop / service_status / service_register / service_unregister
★ profile_name、service_path、mql5_program_name、mql5_program_path、file_glob、file_target、file_format、compile_options

## 代理调用
send_web_request、subagent_tool_request
