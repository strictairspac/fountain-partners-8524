PROFILE = {'title': '石水公园·喷泉养护派工',
 'direction': '构型近邻、辖区和资质到期召回',
 'summary': '公园维保台按喷嘴构型和接单空档派修水景。合格团队没有覆盖辖区或没有时间完工时，仍可查到合规的配套夹具接单方。',
 'object': '公园喷泉密封维修工单、维保辖区和构型资质',
 'outcome': '带夹具兼容出处、可开工与预计完工时间的养护派工候选',
 'workflow': ['接公园喷嘴密封维修需求。', '区分直接资质和可用夹具。', '校验接单分钟与证书。', '用故障交接单暂停一个辖区。', '回读剩余养护候选。']}

RECORDS = [{'id': 'FT-JET',
  'kind': 'team',
  'territories': ['park-a', 'park-b'],
  'repair': ['gasket'],
  'editions': ['jets-7'],
  'suspended': [],
  'earliest': 220,
  'available': 120,
  'committed': 40,
  'certificate_until': 900,
  'certificate': 'FC-72',
  'revision': 1},
 {'id': 'FT-BAS',
  'kind': 'team',
  'territories': ['park-a', 'park-b'],
  'repair': ['gasket'],
  'editions': ['jets-6'],
  'suspended': [],
  'earliest': 180,
  'available': 120,
  'committed': 40,
  'certificate_until': 900,
  'certificate': 'FC-80',
  'revision': 1},
 {'id': 'FT-EST',
  'kind': 'team',
  'territories': ['park-a', 'park-b'],
  'repair': ['gasket'],
  'editions': ['jets-7'],
  'suspended': [],
  'earliest': 220,
  'available': 120,
  'committed': 40,
  'certificate_until': 240,
  'certificate': 'FC-72',
  'revision': 1}]

POLICY = {'compatibility': {'jets-7': ['jets-6']}, 'limit': 8}

OTHER_POLICY = {'compatibility': {'jets-7': ['jets-6']}, 'limit': 6}

DEMOS = [({'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 280},
  'FT-JET'),
 ({'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 45, 'latest': 220},
  None),
 ({'district': 'park-a', 'repair': 'gasket', 'edition': 'jets-7', 'minutes': 70, 'latest': 280},
  'FT-BAS')]

COMMANDS = {'suspend_district': '根据市政凭证暂停一个辖区。', 'dispatch_service': '按当前技术和工时容量确认派工。'}
