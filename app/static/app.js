/* Laptop Group Assistant — Client UI & UX Controller */

const state = {
  view: "dashboard",
  auth: { authenticated: false, user: null, has_users: false, registration_open: true, cloud_runtime: false, is_cloud: false },
  authMode: "login",
  pollTimer: null,
  dashboard: null,
  laptops: [],
  groups: [],
  templates: [],
  schedule: [],
  history: [],
  settings: null,
  selectedScheduleId: null,
  laptopFilter: "all",
  laptopSearch: "",
  scheduleFilter: "active",
  knownDueIds: new Set(),
};

const TEMPLATE_CHIPS = [
  "{sku}",
  "{name}",
  "{cpu}",
  "{ram}",
  "{storage}",
  "{gpu_or_onboard}",
  "{screen}",
  "{condition}",
  "{price}",
  "{warranty}",
  "{location}",
  "{contact}",
  "{highlights_line}",
  "{Mới về|Cần bán|Góc pass lại}",
];

const CUSTOM_OPT = "__custom__";

const BRAND_MODELS = {
  Lenovo: [
    {
      label: "ThinkPad X1 Series",
      items: [
        "ThinkPad X1 Carbon Gen 6",
        "ThinkPad X1 Carbon Gen 7",
        "ThinkPad X1 Carbon Gen 8",
        "ThinkPad X1 Carbon Gen 9",
        "ThinkPad X1 Carbon Gen 10",
        "ThinkPad X1 Carbon Gen 11",
        "ThinkPad X1 Carbon Gen 12",
        "ThinkPad X1 Yoga Gen 5",
        "ThinkPad X1 Yoga Gen 6",
        "ThinkPad X1 Yoga Gen 7",
        "ThinkPad X1 Yoga Gen 8",
        "ThinkPad X1 Nano Gen 1",
        "ThinkPad X1 Nano Gen 2",
        "ThinkPad X1 Extreme Gen 3",
        "ThinkPad X1 Extreme Gen 4",
        "ThinkPad X1 Extreme Gen 5",
      ],
    },
    {
      label: "ThinkPad T Series",
      items: [
        "ThinkPad T470s",
        "ThinkPad T480",
        "ThinkPad T480s",
        "ThinkPad T490",
        "ThinkPad T490s",
        "ThinkPad T495",
        "ThinkPad T14 Gen 1",
        "ThinkPad T14 Gen 2",
        "ThinkPad T14 Gen 3",
        "ThinkPad T14 Gen 4",
        "ThinkPad T14 Gen 5",
        "ThinkPad T14s Gen 1",
        "ThinkPad T14s Gen 2",
        "ThinkPad T14s Gen 3",
        "ThinkPad T14s Gen 4",
        "ThinkPad T15 Gen 1",
        "ThinkPad T15 Gen 2",
        "ThinkPad T16 Gen 1",
        "ThinkPad T16 Gen 2",
      ],
    },
    {
      label: "ThinkPad X / L / P / E Series",
      items: [
        "ThinkPad X270",
        "ThinkPad X280",
        "ThinkPad X390",
        "ThinkPad X13 Gen 1",
        "ThinkPad X13 Gen 2",
        "ThinkPad X13 Gen 3",
        "ThinkPad X13 Gen 4",
        "ThinkPad L14 Gen 2",
        "ThinkPad L14 Gen 3",
        "ThinkPad L15 Gen 2",
        "ThinkPad E14 Gen 4",
        "ThinkPad E14 Gen 5",
        "ThinkPad E15 Gen 4",
        "ThinkPad P1 Gen 4",
        "ThinkPad P1 Gen 5",
        "ThinkPad P14s Gen 2",
        "ThinkPad P14s Gen 3",
        "ThinkPad P15 Gen 2",
        "ThinkPad P16s Gen 2",
        "ThinkPad P52",
        "ThinkPad P53",
      ],
    },
    {
      label: "IdeaPad & Yoga",
      items: [
        "IdeaPad 3 15",
        "IdeaPad Slim 3 14",
        "IdeaPad Slim 3 15",
        "IdeaPad Slim 5 14",
        "IdeaPad Slim 5 16",
        "IdeaPad Pro 5 14",
        "IdeaPad Pro 5 16",
        "Lenovo Yoga Slim 7",
        "Lenovo Yoga Slim 7 Pro",
        "Lenovo Yoga 7i 2-in-1",
      ],
    },
    {
      label: "Legion & LOQ Gaming",
      items: [
        "Lenovo LOQ 15IRH8",
        "Lenovo LOQ 15IAX9",
        "Lenovo Legion 5 2021",
        "Lenovo Legion 5 2022",
        "Lenovo Legion 5 2023",
        "Lenovo Legion 5 Pro 2022",
        "Lenovo Legion 5 Pro 2023",
        "Lenovo Legion Slim 5",
        "Lenovo Legion 7",
      ],
    },
  ],
  Dell: [
    {
      label: "Dell XPS",
      items: [
        "Dell XPS 13 9370",
        "Dell XPS 13 9380",
        "Dell XPS 13 7390",
        "Dell XPS 13 9300",
        "Dell XPS 13 9310",
        "Dell XPS 13 9315",
        "Dell XPS 13 9320 Plus",
        "Dell XPS 13 9340",
        "Dell XPS 15 9570",
        "Dell XPS 15 7590",
        "Dell XPS 15 9500",
        "Dell XPS 15 9510",
        "Dell XPS 15 9520",
        "Dell XPS 15 9530",
        "Dell XPS 17 9710",
        "Dell XPS 17 9720",
      ],
    },
    {
      label: "Dell Latitude",
      items: [
        "Dell Latitude 3420",
        "Dell Latitude 3430",
        "Dell Latitude 3440",
        "Dell Latitude 5480",
        "Dell Latitude 5490",
        "Dell Latitude 5400",
        "Dell Latitude 5410",
        "Dell Latitude 5420",
        "Dell Latitude 5430",
        "Dell Latitude 5440",
        "Dell Latitude 5510",
        "Dell Latitude 5520",
        "Dell Latitude 5530",
        "Dell Latitude 5540",
        "Dell Latitude 7390",
        "Dell Latitude 7480",
        "Dell Latitude 7490",
        "Dell Latitude 7400",
        "Dell Latitude 7410",
        "Dell Latitude 7420",
        "Dell Latitude 7430",
        "Dell Latitude 7440",
        "Dell Latitude 9420",
        "Dell Latitude 9430",
      ],
    },
    {
      label: "Dell Precision (Workstation)",
      items: [
        "Dell Precision 3550",
        "Dell Precision 3560",
        "Dell Precision 3570",
        "Dell Precision 5530",
        "Dell Precision 5540",
        "Dell Precision 5550",
        "Dell Precision 5560",
        "Dell Precision 5570",
        "Dell Precision 7540",
        "Dell Precision 7550",
        "Dell Precision 7560",
      ],
    },
    {
      label: "Inspiron / Vostro / Gaming",
      items: [
        "Dell Inspiron 14 5410",
        "Dell Inspiron 14 5420",
        "Dell Inspiron 14 5430",
        "Dell Inspiron 14 7420 2-in-1",
        "Dell Inspiron 14 7430",
        "Dell Inspiron 15 3511",
        "Dell Inspiron 15 3520",
        "Dell Inspiron 15 3530",
        "Dell Inspiron 15 5520",
        "Dell Vostro 3420",
        "Dell Vostro 3510",
        "Dell Vostro 3520",
        "Dell Vostro 5510",
        "Dell G3 3500",
        "Dell G15 5511",
        "Dell G15 5515",
        "Dell G15 5520",
        "Dell G15 5525",
        "Dell G15 5530",
        "Alienware m15 R6",
        "Alienware m16",
      ],
    },
  ],
  HP: [
    {
      label: "HP EliteBook",
      items: [
        "HP EliteBook 830 G6",
        "HP EliteBook 830 G7",
        "HP EliteBook 830 G8",
        "HP EliteBook 830 G9",
        "HP EliteBook 840 G5",
        "HP EliteBook 840 G6",
        "HP EliteBook 840 G7",
        "HP EliteBook 840 G8",
        "HP EliteBook 840 G9",
        "HP EliteBook 840 G10",
        "HP EliteBook 845 G7",
        "HP EliteBook 845 G8",
        "HP EliteBook 845 G9",
        "HP EliteBook 845 G10",
        "HP EliteBook 850 G7",
        "HP EliteBook 850 G8",
        "HP EliteBook 1040 G7",
        "HP EliteBook 1040 G8",
        "HP Elite Dragonfly G2",
      ],
    },
    {
      label: "HP ProBook & ZBook",
      items: [
        "HP ProBook 430 G7",
        "HP ProBook 440 G7",
        "HP ProBook 440 G8",
        "HP ProBook 440 G9",
        "HP ProBook 440 G10",
        "HP ProBook 450 G8",
        "HP ProBook 450 G9",
        "HP ProBook 450 G10",
        "HP ZBook Firefly 14 G7",
        "HP ZBook Firefly 14 G8",
        "HP ZBook Firefly 14 G9",
        "HP ZBook Power G8",
        "HP ZBook Studio G8",
        "HP ZBook Fury 15 G7",
        "HP ZBook Fury 15 G8",
      ],
    },
    {
      label: "HP Envy / Spectre / Pavilion",
      items: [
        "HP Envy 13",
        "HP Envy x360 13",
        "HP Envy x360 14",
        "HP Envy x360 15",
        "HP Spectre x360 13",
        "HP Spectre x360 14",
        "HP Pavilion 14",
        "HP Pavilion 15",
        "HP Pavilion Aero 13",
      ],
    },
    {
      label: "HP Victus & Omen Gaming",
      items: [
        "HP Victus 15",
        "HP Victus 16",
        "HP Omen 15",
        "HP Omen 16",
      ],
    },
  ],
  ASUS: [
    {
      label: "Zenbook & ExpertBook",
      items: [
        "ASUS Zenbook 13 OLED",
        "ASUS Zenbook 14 UX425",
        "ASUS Zenbook 14 OLED UX3402",
        "ASUS Zenbook 14 OLED UX3405",
        "ASUS Zenbook Pro 14 OLED",
        "ASUS Zenbook Duo",
        "ASUS ExpertBook B1",
        "ASUS ExpertBook B5",
        "ASUS ExpertBook B9",
      ],
    },
    {
      label: "ASUS Vivobook",
      items: [
        "ASUS Vivobook 14 X1402",
        "ASUS Vivobook 14 OLED",
        "ASUS Vivobook 15 X1502",
        "ASUS Vivobook 15 X1504",
        "ASUS Vivobook 15 OLED",
        "ASUS Vivobook 16X",
        "ASUS Vivobook Pro 14 OLED",
        "ASUS Vivobook Pro 15 OLED",
        "ASUS Vivobook Pro 16 OLED",
      ],
    },
    {
      label: "ASUS TUF & ROG Gaming",
      items: [
        "ASUS TUF Gaming A15",
        "ASUS TUF Gaming F15",
        "ASUS TUF Gaming F17",
        "ASUS TUF Dash F15",
        "ASUS ROG Zephyrus G14",
        "ASUS ROG Zephyrus G14 2023",
        "ASUS ROG Zephyrus G15",
        "ASUS ROG Zephyrus G16",
        "ASUS ROG Zephyrus M16",
        "ASUS ROG Strix G15",
        "ASUS ROG Strix G16",
        "ASUS ROG Strix G17",
        "ASUS ROG Strix Scar 16",
      ],
    },
  ],
  Apple: [
    {
      label: "MacBook Air",
      items: [
        "MacBook Air 2019 (Intel)",
        "MacBook Air 2020 (Intel)",
        "MacBook Air M1 2020",
        'MacBook Air M2 13"',
        'MacBook Air M2 15"',
        'MacBook Air M3 13"',
        'MacBook Air M3 15"',
      ],
    },
    {
      label: "MacBook Pro",
      items: [
        'MacBook Pro 13" 2019 (Intel)',
        'MacBook Pro 13" 2020 (Intel)',
        'MacBook Pro 13" M1',
        'MacBook Pro 13" M2',
        'MacBook Pro 14" M1 Pro',
        'MacBook Pro 14" M1 Max',
        'MacBook Pro 14" M2 Pro',
        'MacBook Pro 14" M3',
        'MacBook Pro 14" M3 Pro',
        'MacBook Pro 14" M4',
        'MacBook Pro 14" M4 Pro',
        'MacBook Pro 15" 2019 (Intel)',
        'MacBook Pro 16" 2019 (Intel)',
        'MacBook Pro 16" M1 Pro',
        'MacBook Pro 16" M1 Max',
        'MacBook Pro 16" M2 Pro',
        'MacBook Pro 16" M3 Pro',
        'MacBook Pro 16" M4 Pro',
      ],
    },
  ],
  Acer: [
    {
      label: "Aspire & Swift",
      items: [
        "Acer Aspire 3",
        "Acer Aspire 5",
        "Acer Aspire 7",
        "Acer Swift 3",
        "Acer Swift 5",
        "Acer Swift X",
        "Acer Swift Go 14",
        "Acer TravelMate P2",
      ],
    },
    {
      label: "Nitro & Predator Gaming",
      items: [
        "Acer Nitro 5",
        "Acer Nitro V 15",
        "Acer Nitro 16",
        "Acer Predator Helios 300",
        "Acer Predator Helios Neo 16",
        "Acer Predator Triton 300",
      ],
    },
  ],
  MSI: [
    {
      label: "Văn phòng & Doanh nhân",
      items: [
        "MSI Modern 14",
        "MSI Modern 15",
        "MSI Prestige 14",
        "MSI Prestige 15",
        "MSI Summit E13 Flip",
        "MSI Summit E14",
      ],
    },
    {
      label: "Gaming",
      items: [
        "MSI GF63 Thin",
        "MSI Thin 15",
        "MSI Cyborg 15",
        "MSI Bravo 15",
        "MSI Katana GF66",
        "MSI Katana 15",
        "MSI Sword 15",
        "MSI Sword 16",
        "MSI Vector GP68",
        "MSI Stealth 15M",
      ],
    },
  ],
  Microsoft: [
    {
      label: "Surface Series",
      items: [
        "Surface Laptop 3",
        "Surface Laptop 4",
        "Surface Laptop 5",
        "Surface Laptop 6",
        "Surface Laptop Go 2",
        "Surface Laptop Go 3",
        "Surface Pro 7",
        "Surface Pro 7+",
        "Surface Pro 8",
        "Surface Pro 9",
        "Surface Pro 10",
        "Surface Book 3",
        "Surface Laptop Studio",
      ],
    },
  ],
  LG: [
    {
      label: "LG Gram",
      items: [
        "LG Gram 14",
        "LG Gram 15",
        "LG Gram 16",
        "LG Gram 17",
        "LG Gram Style 14",
        "LG Gram SuperSlim 15",
      ],
    },
  ],
  Gigabyte: [
    {
      label: "Gigabyte & Aorus",
      items: ["Gigabyte G5", "Gigabyte G6", "Gigabyte Aorus 15", "Gigabyte Aero 15", "Gigabyte Aero 16"],
    },
  ],
  Samsung: [
    {
      label: "Galaxy Book",
      items: [
        "Samsung Galaxy Book2 Pro",
        "Samsung Galaxy Book3",
        "Samsung Galaxy Book3 Pro",
        "Samsung Galaxy Book3 360",
        "Samsung Galaxy Book4 Pro",
      ],
    },
  ],
};

const CPU_GROUPS = [
  {
    label: "Intel Core Ultra & Thế hệ 14",
    items: [
      "Intel Core 5 120U",
      "Intel Core 7 150U",
      "Intel Core Ultra 5 125U",
      "Intel Core Ultra 5 125H",
      "Intel Core Ultra 7 155U",
      "Intel Core Ultra 7 155H",
      "Intel Core Ultra 9 185H",
      "Intel Core Ultra 5 226V",
      "Intel Core Ultra 7 258V",
      "Intel Core i5-14450HX",
      "Intel Core i7-14650HX",
      "Intel Core i7-14700HX",
      "Intel Core i9-14900HX",
    ],
  },
  {
    label: "Intel Core Thế hệ 13",
    items: [
      "Intel Core i3-1315U",
      "Intel Core i5-1335U",
      "Intel Core i5-1340P",
      "Intel Core i5-13420H",
      "Intel Core i5-13450HX",
      "Intel Core i5-13500H",
      "Intel Core i7-1355U",
      "Intel Core i7-1360P",
      "Intel Core i7-13620H",
      "Intel Core i7-13650HX",
      "Intel Core i7-13700H",
      "Intel Core i7-13700HX",
      "Intel Core i9-13900H",
    ],
  },
  {
    label: "Intel Core Thế hệ 12",
    items: [
      "Intel Core i3-1215U",
      "Intel Core i5-1235U",
      "Intel Core i5-1245U",
      "Intel Core i5-1240P",
      "Intel Core i5-12450H",
      "Intel Core i5-12500H",
      "Intel Core i7-1255U",
      "Intel Core i7-1265U",
      "Intel Core i7-1260P",
      "Intel Core i7-12650H",
      "Intel Core i7-12700H",
      "Intel Core i7-12800H",
      "Intel Core i9-12900H",
    ],
  },
  {
    label: "Intel Core Thế hệ 11",
    items: [
      "Intel Core i3-1115G4",
      "Intel Core i5-1135G7",
      "Intel Core i5-1145G7",
      "Intel Core i5-11300H",
      "Intel Core i5-11400H",
      "Intel Core i7-1165G7",
      "Intel Core i7-1185G7",
      "Intel Core i7-11800H",
      "Intel Core i9-11900H",
    ],
  },
  {
    label: "Intel Core Thế hệ 10",
    items: [
      "Intel Core i3-1005G1",
      "Intel Core i5-10210U",
      "Intel Core i5-10310U",
      "Intel Core i5-1035G1",
      "Intel Core i5-10300H",
      "Intel Core i7-10510U",
      "Intel Core i7-10610U",
      "Intel Core i7-1065G7",
      "Intel Core i7-10750H",
      "Intel Core i7-10850H",
      "Intel Core i9-10885H",
    ],
  },
  {
    label: "Intel Core Thế hệ 6 - 9 & Xeon",
    items: [
      "Intel Core i5-6200U",
      "Intel Core i5-6300U",
      "Intel Core i7-6600U",
      "Intel Core i5-7200U",
      "Intel Core i5-7300U",
      "Intel Core i7-7600U",
      "Intel Core i7-7700HQ",
      "Intel Core i5-8250U",
      "Intel Core i5-8350U",
      "Intel Core i5-8365U",
      "Intel Core i7-8550U",
      "Intel Core i7-8650U",
      "Intel Core i7-8665U",
      "Intel Core i5-8300H",
      "Intel Core i7-8750H",
      "Intel Core i5-9300H",
      "Intel Core i7-9750H",
      "Intel Core i9-9880H",
      "Intel Xeon E-2176M",
      "Intel Xeon E-2276M",
      "Intel Xeon W-10855M",
      "Intel Xeon W-11855M",
    ],
  },
  {
    label: "AMD Ryzen (3000 - 8000 / AI)",
    items: [
      "Ryzen 3 5300U",
      "Ryzen 5 3500U",
      "Ryzen 5 4500U",
      "Ryzen 5 4600H",
      "Ryzen 7 4700U",
      "Ryzen 7 4800H",
      "Ryzen 5 5500U",
      "Ryzen 5 5600H",
      "Ryzen 5 5625U",
      "Ryzen 7 5700U",
      "Ryzen 7 5800H",
      "Ryzen 7 5825U",
      "Ryzen 5 6600H",
      "Ryzen 7 6800U",
      "Ryzen 7 6800H",
      "Ryzen 5 7520U",
      "Ryzen 5 7530U",
      "Ryzen 5 7535HS",
      "Ryzen 7 7730U",
      "Ryzen 7 7735HS",
      "Ryzen 7 7840HS",
      "Ryzen 9 7940HS",
      "Ryzen 5 8645HS",
      "Ryzen 7 8845HS",
      "Ryzen AI 9 HX 370",
    ],
  },
  {
    label: "Apple Silicon",
    items: [
      "Apple M1",
      "Apple M1 Pro",
      "Apple M1 Max",
      "Apple M2",
      "Apple M2 Pro",
      "Apple M2 Max",
      "Apple M3",
      "Apple M3 Pro",
      "Apple M3 Max",
      "Apple M4",
      "Apple M4 Pro",
    ],
  },
];

const RAM_GROUPS = [
  {
    label: "4GB - 8GB",
    items: [
      "4GB DDR4",
      "8GB DDR3L",
      "8GB DDR4",
      "8GB LPDDR4x",
      "8GB DDR5",
      "8GB LPDDR5",
      "8GB Unified (Apple)",
    ],
  },
  {
    label: "12GB - 16GB",
    items: [
      "12GB DDR4",
      "12GB DDR5",
      "16GB DDR3L",
      "16GB DDR4",
      "16GB LPDDR4x",
      "16GB DDR5",
      "16GB LPDDR5",
      "16GB LPDDR5x",
      "16GB Unified (Apple)",
    ],
  },
  {
    label: "18GB - 24GB",
    items: ["18GB Unified (Apple)", "24GB DDR4", "24GB DDR5", "24GB Unified (Apple)"],
  },
  {
    label: "32GB - 48GB",
    items: [
      "32GB DDR4",
      "32GB LPDDR4x",
      "32GB DDR5",
      "32GB LPDDR5",
      "32GB LPDDR5x",
      "32GB Unified (Apple)",
      "36GB Unified (Apple)",
      "48GB DDR5",
      "48GB Unified (Apple)",
    ],
  },
  {
    label: "64GB - 128GB",
    items: ["64GB DDR4", "64GB DDR5", "64GB Unified (Apple)", "128GB DDR5"],
  },
];

const SSD_GROUPS = [
  {
    label: "120GB - 256GB",
    items: [
      "120GB SSD SATA",
      "128GB SSD SATA",
      "128GB SSD NVMe",
      "240GB SSD SATA",
      "256GB SSD SATA",
      "256GB SSD NVMe",
      "256GB SSD Apple",
    ],
  },
  {
    label: "500GB - 512GB",
    items: [
      "500GB SSD NVMe",
      "512GB SSD SATA",
      "512GB SSD NVMe",
      "512GB SSD NVMe Gen 4",
      "512GB SSD Apple",
    ],
  },
  {
    label: "1TB - 4TB",
    items: [
      "1TB SSD NVMe",
      "1TB SSD NVMe Gen 4",
      "1TB SSD Apple",
      "2TB SSD NVMe",
      "2TB SSD NVMe Gen 4",
      "4TB SSD NVMe",
    ],
  },
];

const HDD_GROUPS = [
  {
    label: "Ổ HDD truyền thống",
    items: ["320GB HDD", "500GB HDD", "1TB HDD", "2TB HDD"],
  },
  {
    label: "Ổ SSD phụ gắn thêm",
    items: ["256GB SSD phụ", "512GB SSD phụ", "1TB SSD phụ", "2TB SSD phụ"],
  },
];

const GPU_GROUPS = [
  {
    label: "Đồ họa tích hợp (Onboard)",
    items: [
      "Intel UHD Graphics",
      "Intel Iris Plus Graphics",
      "Intel Iris Xe Graphics",
      "Intel Arc Graphics",
      "AMD Radeon Graphics",
      "AMD Radeon 680M / 780M",
      "Apple GPU tích hợp",
    ],
  },
  {
    label: "Card rời MX / GTX",
    items: [
      "NVIDIA MX150 / MX250 2GB",
      "NVIDIA MX350 / MX450 2GB",
      "GTX 1050 4GB",
      "GTX 1050 Ti 4GB",
      "GTX 1650 4GB",
      "GTX 1650 Ti 4GB",
      "GTX 1660 Ti 6GB",
    ],
  },
  {
    label: "Card rời RTX (Gaming / Đồ họa)",
    items: [
      "RTX 2050 4GB",
      "RTX 2060 6GB",
      "RTX 2070 8GB",
      "RTX 3050 4GB",
      "RTX 3050 6GB",
      "RTX 3050 Ti 4GB",
      "RTX 3060 6GB",
      "RTX 3070 8GB",
      "RTX 3070 Ti 8GB",
      "RTX 4050 6GB",
      "RTX 4060 8GB",
      "RTX 4070 8GB",
      "RTX 4080 12GB",
    ],
  },
  {
    label: "Card Workstation (Quadro / RTX A)",
    items: [
      "NVIDIA Quadro P1000 4GB",
      "NVIDIA Quadro P2000 4GB",
      "NVIDIA Quadro T1000 4GB",
      "NVIDIA Quadro T2000 4GB",
      "NVIDIA Quadro RTX 3000 6GB",
      "NVIDIA T500 / T600 4GB",
      "NVIDIA RTX A1000 4GB",
      "NVIDIA RTX A2000 8GB",
      "NVIDIA RTX A3000 6GB",
    ],
  },
];

const SCREEN_GROUPS = [
  {
    label: "12.5 - 13.6 inch (Mỏng nhẹ)",
    items: [
      "12.5 inch FHD IPS",
      "13.3 inch FHD IPS",
      "13.3 inch FHD IPS Cảm ứng",
      "13.3 inch Retina (MacBook)",
      "13.4 inch FHD+ IPS",
      "13.4 inch OLED 3.5K Cảm ứng",
      "13.6 inch Liquid Retina",
    ],
  },
  {
    label: "14 - 14.5 inch (Phổ biến)",
    items: [
      "14 inch HD+ chống chói",
      "14 inch FHD IPS chống chói",
      "14 inch FHD IPS Cảm ứng",
      "14 inch FHD+ IPS",
      "14 inch FHD+ IPS chống chói",
      "14 inch 2K / QHD+ IPS",
      "14 inch 2.8K OLED 90Hz/120Hz",
      "14 inch QHD+ 165Hz",
      "14.2 inch Liquid Retina XDR 120Hz",
      "14.5 inch 2.8K OLED 120Hz",
    ],
  },
  {
    label: "15.3 - 17.3 inch (Màn lớn / Gaming)",
    items: [
      "15.3 inch Liquid Retina",
      "15.6 inch HD chống chói",
      "15.6 inch FHD IPS",
      "15.6 inch FHD 120Hz/144Hz",
      "15.6 inch FHD OLED",
      "15.6 inch 4K OLED",
      "16 inch FHD+ IPS",
      "16 inch FHD+ 165Hz",
      "16 inch WQXGA (2.5K) 165Hz/240Hz",
      "16.2 inch Liquid Retina XDR 120Hz",
      "17.3 inch FHD 144Hz",
    ],
  },
];

const WARRANTY_OPTIONS = [
  "Bao test 3 ngày, bảo hành 1 tháng",
  "Bao test 7 ngày, bảo hành 1 tháng",
  "Bao test 7 ngày, bảo hành 3 tháng",
  "Bao test 10 ngày, bảo hành 3 tháng",
  "Bao test 10 ngày, bảo hành 6 tháng",
  "Bảo hành 6 tháng, lỗi 1 đổi 1 tuần đầu",
  "Bảo hành 12 tháng",
  "Còn bảo hành chính hãng",
  "Bao test trực tiếp tại chỗ",
];

const CONDITION_OPTIONS = [
  "Đẹp 99% như mới, nguyên bản, pin tốt",
  "Đẹp 98%, pin 4-5 tiếng, nguyên bản chưa sửa chữa",
  "Đẹp 97%, xước dăm nhẹ theo thời gian, hoạt động ổn định",
  "Đẹp 95%, ngoại hình khá, máy chạy mát ổn định",
  "Lướt đẹp 99%, fullbox, pin 94%+",
  "Hàng likenew nhập Mỹ/Nhật, phím đẹp",
];

const LOCATION_SUGGESTIONS = [
  "Cầu Giấy, Hà Nội",
  "Đống Đa, Hà Nội",
  "Thanh Xuân, Hà Nội",
  "Hai Bà Trưng, Hà Nội",
  "Bình Thạnh, TP.HCM",
  "Quận 10, TP.HCM",
  "Tân Bình, TP.HCM",
  "Thủ Đức, TP.HCM",
  "Hải Châu, Đà Nẵng",
];

const STATUS_LAPTOP_MAP = {
  available: { label: "Đang bán", cls: "badge-ok" },
  deposited: { label: "Đã cọc", cls: "badge-warn" },
  sold: { label: "Đã bán", cls: "badge-neutral" },
};

const STATUS_SCHED_MAP = {
  pending: { label: "Chờ đăng", cls: "badge-warn" },
  prepared: { label: "Đã chuẩn bị", cls: "badge-ok" },
  posted: { label: "Đã đăng", cls: "badge-ok" },
  awaiting_approval: { label: "Chờ duyệt", cls: "badge-warn" },
  skipped: { label: "Đã bỏ qua", cls: "badge-neutral" },
};

function formatSkuTag(sku) {
  return sku ? `<span class="sku-badge">${esc(sku)}</span>` : "";
}

function formatLaptopLabel(l) {
  const prefix = l.sku ? `[${l.sku}] ` : "";
  const imgInfo = l.image_count ? ` • ${l.image_count} ảnh` : "";
  return `${prefix}${l.name} (${formatVnd(l.price_vnd)}${imgInfo})`;
}

function suggestNextSku() {
  const existing = new Set(
    state.laptops.map((l) => String(l.sku || "").trim().toUpperCase()).filter(Boolean)
  );
  let maxNum = 0;
  for (const code of existing) {
    if (code.startsWith("LT-") && /^\d+$/.test(code.slice(3))) {
      maxNum = Math.max(maxNum, parseInt(code.slice(3), 10));
    }
  }
  let idx = Math.max(1, maxNum + 1);
  while (existing.has(`LT-${String(idx).padStart(3, "0")}`)) {
    idx += 1;
  }
  return `LT-${String(idx).padStart(3, "0")}`;
}

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatVnd(amount) {
  const num = Number(amount || 0);
  if (!num || num <= 0) return "Thương lượng";
  return num.toLocaleString("vi-VN") + " đ";
}

function formatDt(iso) {
  if (!iso) return "";
  const clean = iso.replace("T", " ").slice(0, 16);
  const [datePart, timePart] = clean.split(" ");
  if (!datePart) return clean;
  const [, m, d] = datePart.split("-");
  return `${timePart || ""} • ${d}/${m}`;
}

function localInputNow(offsetMinutes = 2) {
  const d = new Date(Date.now() + offsetMinutes * 60000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function api(url, options = {}) {
  const { timeoutMs: rawTimeout, ...fetchOptions } = options;
  const controller = new AbortController();
  const timeoutMs = Number(rawTimeout || 25000);
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const opts = {
    credentials: "same-origin",
    ...fetchOptions,
    signal: fetchOptions.signal || controller.signal,
    headers: { "Content-Type": "application/json", ...(fetchOptions.headers || {}) },
  };
  let res;
  try {
    res = await fetch(url, opts);
  } catch (err) {
    if (err && err.name === "AbortError") {
      throw new Error("Kết nối máy chủ quá lâu (timeout). Vui lòng thử lại sau vài giây.");
    }
    throw new Error("Không thể kết nối máy chủ. Kiểm tra mạng hoặc đợi Render khởi động xong.");
  } finally {
    clearTimeout(timer);
  }
  let data = null;
  const text = await res.text();
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    const isHtml = /^\s*</.test(text || "");
    data = {
      detail: isHtml
        ? `Máy chủ tạm thời chưa phản hồi (HTTP ${res.status}). Nếu đang dùng gói Free, vui lòng đợi 5-10 giây rồi thử lại.`
        : text,
    };
  }
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    await checkAuthAndBoot(true);
    throw new Error("Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại.");
  }
  if (!res.ok) {
    throw new Error((data && (data.detail || data.message)) || `HTTP ${res.status}`);
  }
  return data;
}

function showToast(message, tone = "default") {
  const container = document.getElementById("toast-container");
  const el = document.createElement("div");
  el.className = `toast-item ${tone === "ok" ? "ok" : tone === "warn" ? "warn" : ""}`;
  el.textContent = message;
  container.appendChild(el);
  setTimeout(() => {
    el.remove();
  }, 4200);
}

function playSoftChime() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    [523.25, 659.25].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.06, ctx.currentTime + idx * 0.14);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + idx * 0.14 + 0.25);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + idx * 0.14);
      osc.stop(ctx.currentTime + idx * 0.14 + 0.27);
    });
  } catch {
    // AudioContext may be blocked before user interaction.
  }
}

async function copyTextBrowser(text) {
  if (!navigator.clipboard || !navigator.clipboard.writeText) return false;
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    return false;
  }
}

// ---------------------------------------------------------------------------
// Data Loading & Polling
// ---------------------------------------------------------------------------

async function refreshAll(silentDueCheck = false, preloadedData = null) {
  const data = preloadedData || (await api("/api/bootstrap"));
  const dashboard = data.dashboard || {};

  state.dashboard = dashboard;
  state.laptops = data.laptops || [];
  state.groups = data.groups || [];
  state.templates = data.templates || [];
  state.schedule = data.schedule || [];
  state.history = data.history || [];
  state.settings = data.settings || {};

  // Detect newly due items
  const currentDueIds = new Set((dashboard.due_now || []).map((i) => i.id));
  if (silentDueCheck) {
    let newDueItem = null;
    for (const item of dashboard.due_now || []) {
      if (!state.knownDueIds.has(item.id)) {
        newDueItem = item;
        break;
      }
    }
    if (newDueItem) {
      if (dashboard.sound_alert_enabled) playSoftChime();
      showToast(`Đến giờ đăng: ${newDueItem.laptop_name} → ${newDueItem.group_name}`, "warn");
      if ("Notification" in window && Notification.permission === "granted") {
        new Notification(`Đến giờ đăng: ${newDueItem.laptop_name}`, {
          body: `Nhóm: ${newDueItem.group_name} — Bấm vào app để 1-Click Chuẩn bị.`,
        });
      }
    }
  }
  state.knownDueIds = currentDueIds;

  // Auto-select top due or pending schedule item if none selected
  if (!state.selectedScheduleId || !state.schedule.some((s) => s.id === state.selectedScheduleId)) {
    const preferred =
      (dashboard.due_now && dashboard.due_now[0]) ||
      (dashboard.upcoming && dashboard.upcoming[0]) ||
      state.schedule[0];
    state.selectedScheduleId = preferred ? preferred.id : null;
  }

  renderHeader();
  renderCurrentView();
  renderAssistantPanel();
}

function renderHeader() {
  const dash = state.dashboard;
  if (!dash) return;
  const rateText = document.getElementById("top-rate-text");
  const ratePill = document.getElementById("top-rate-pill");
  rateText.textContent = `${dash.posted_today} / ${dash.daily_limit} bài`;
  ratePill.style.borderColor =
    dash.posted_today >= dash.daily_limit ? "var(--danger-border)" : "var(--border-subtle)";

  const badge = document.getElementById("badge-due-count");
  const dueLen = (dash.due_now || []).length;
  badge.textContent = String(dueLen);
  badge.classList.toggle("hidden", dueLen === 0);
}

function switchView(viewName) {
  state.view = viewName;
  document.querySelectorAll(".rail-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewName);
  });
  document.querySelectorAll(".view-section").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `view-${viewName}`);
  });
  renderCurrentView();
}

function renderCurrentView() {
  switch (state.view) {
    case "dashboard":
      renderDashboard();
      break;
    case "laptops":
      renderLaptops();
      break;
    case "groups":
      renderGroups();
      break;
    case "templates":
      renderTemplates();
      break;
    case "schedule":
      renderSchedule();
      break;
    case "history":
      renderHistory();
      break;
    case "settings":
      renderSettings();
      break;
  }
}

// ---------------------------------------------------------------------------
// 1. Dashboard View
// ---------------------------------------------------------------------------

function renderDashboard() {
  const container = document.getElementById("dashboard-content");
  const dash = state.dashboard;
  if (!dash) return;

  if (dash.total_laptops === 0 && dash.active_groups === 0) {
    container.innerHTML = `
      <div class="welcome-hero">
        <div class="hero-emblem">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M2 20h20"/></svg>
        </div>
        <h1>Laptop Group Assistant</h1>
        <p>Trợ lý chuẩn bị nội dung bán laptop, nhắc lịch giãn cách và mở nhanh từng hội nhóm Facebook an toàn.</p>
        <div class="hero-actions">
          <button class="btn btn-primary" onclick="openLaptopModal()">+ Thêm Laptop đầu tiên</button>
          <button class="btn btn-secondary" onclick="seedDemo()">Tạo dữ liệu mẫu thử nghiệm</button>
        </div>
        <div class="hero-card">
          <h3>Quy trình 3 bước an toàn cho tài khoản Facebook</h3>
          <ol>
            <li>Nhập cấu hình máy + thư mục ảnh vào <strong>Kho Laptop</strong> và danh sách <strong>Hội nhóm</strong>.</li>
            <li>Dùng <strong>Tạo lịch thông minh</strong> để tự giãn cách thời gian và biến tấu nội dung khác nhau cho từng nhóm.</li>
            <li>Khi có nhắc lịch, bấm <strong>1-Click Chuẩn bị</strong> (Copy bài + Mở ảnh + Mở nhóm) rồi bạn tự dán và bấm Đăng.</li>
          </ol>
        </div>
      </div>
    `;
    return;
  }

  const readyGroups = state.groups.filter((g) => g.is_active && g.cooldown_remaining_hours <= 0).length;
  const dueNow = dash.due_now || [];
  const upcoming = dash.upcoming || [];

  container.innerHTML = `
    <div class="view-header">
      <div>
        <h1 class="view-title">Tổng quan & Nhắc việc hôm nay</h1>
        <p class="view-subtitle">Nhịp đăng an toàn tối đa ${dash.daily_limit} bài/ngày • Giãn cách tối thiểu ${dash.min_interval_minutes} phút/lần.</p>
      </div>
      <div class="toolbar-actions">
        <button class="btn btn-secondary btn-sm" onclick="switchView('schedule')">Xem tất cả lịch</button>
        <button class="btn btn-primary btn-sm" onclick="openSmartScheduleModal()">+ Tạo lịch thông minh</button>
      </div>
    </div>

    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-label">Đã đăng hôm nay</div>
        <div class="stat-value">${dash.posted_today} / ${dash.daily_limit}</div>
        <div class="stat-hint">${dash.posted_today >= dash.daily_limit ? "Đã đạt ngưỡng an toàn" : "Vẫn trong vùng an toàn"}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Đến giờ đăng ngay</div>
        <div class="stat-value">${dueNow.length}</div>
        <div class="stat-hint">${dueNow.length ? "Click vào thẻ để chuẩn bị" : "Chưa có bài trễ hạn"}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Laptop đang bán</div>
        <div class="stat-value">${dash.available_laptops}</div>
        <div class="stat-hint">Tổng ${dash.total_laptops} máy trong kho</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">Nhóm hết Cooldown</div>
        <div class="stat-value">${readyGroups} / ${dash.active_groups}</div>
        <div class="stat-hint">Sẵn sàng nhận bài mới</div>
      </div>
    </div>

    <div class="section-block">
      <div class="section-heading">
        <h3>Đến giờ đăng ngay (${dueNow.length})</h3>
      </div>
      <div class="item-list">
        ${
          dueNow.length === 0
            ? `<div class="empty-state">Hiện không có bài nào đến hạn. Bạn có thể bấm <strong>Tạo lịch thông minh</strong> để xếp lịch cho các nhóm sẵn sàng.</div>`
            : dueNow.map((item) => renderScheduleCardHtml(item, true)).join("")
        }
      </div>
    </div>

    <div class="section-block">
      <div class="section-heading">
        <h3>Lịch sắp tới (${upcoming.length})</h3>
      </div>
      <div class="item-list">
        ${
          upcoming.length === 0
            ? `<div class="empty-state">Chưa có lịch sắp tới trong hàng đợi.</div>`
            : upcoming.slice(0, 8).map((item) => renderScheduleCardHtml(item, false)).join("")
        }
      </div>
    </div>
  `;
}

function renderScheduleCardHtml(item, isDue) {
  const st = STATUS_SCHED_MAP[item.status] || { label: item.status, cls: "badge-neutral" };
  const selectedCls = state.selectedScheduleId === item.id ? "selected" : "";
  const dueCls = isDue ? "due-highlight" : "";
  const warnCount = (item.warnings || []).filter((w) => w.level !== "info").length;

  return `
    <div class="list-card selectable ${selectedCls} ${dueCls}" onclick="selectScheduleItem(${item.id})">
      <div class="item-main">
        <div class="item-title-row">
          ${formatSkuTag(item.laptop_sku)}
          <span class="item-title">${esc(item.laptop_name)}</span>
          <span class="badge ${st.cls}">${st.label}</span>
          ${isDue ? `<span class="badge badge-warn">Đến giờ</span>` : ""}
          ${warnCount > 0 ? `<span class="badge badge-danger">${warnCount} lưu ý</span>` : ""}
        </div>
        <div class="item-meta">Nhóm: <strong>${esc(item.group_name)}</strong> • Hẹn lúc: <strong>${formatDt(item.scheduled_at)}</strong></div>
        <div class="item-sub">${esc((item.prepared_caption || "").slice(0, 120))}${(item.prepared_caption || "").length > 120 ? "..." : ""}</div>
      </div>
      <div class="item-actions" onclick="event.stopPropagation()">
        ${
          item.status === "pending" || item.status === "prepared"
            ? `<button class="btn btn-primary btn-sm" onclick="prepareSchedule(${item.id})">1-Click Chuẩn bị</button>`
            : ""
        }
        <button class="btn btn-ghost btn-sm" onclick="deleteSchedule(${item.id})">Xóa</button>
      </div>
    </div>
  `;
}

// ---------------------------------------------------------------------------
// 2. Laptops View
// ---------------------------------------------------------------------------

function renderLaptops() {
  const listEl = document.getElementById("laptops-list");
  const q = state.laptopSearch.trim().toLowerCase();
  const filtered = state.laptops.filter((l) => {
    if (state.laptopFilter !== "all" && l.status !== state.laptopFilter) return false;
    if (q) {
      const hay = `${l.sku || ""} ${l.name} ${l.brand} ${l.cpu} ${l.ram} ${l.storage} ${l.gpu}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  if (filtered.length === 0) {
    listEl.innerHTML = `<div class="empty-state">Chưa có laptop nào khớp bộ lọc. Bấm <strong>+ Thêm Laptop</strong> để bắt đầu.</div>`;
    return;
  }

  listEl.innerHTML = filtered
    .map((l) => {
      const st = STATUS_LAPTOP_MAP[l.status] || STATUS_LAPTOP_MAP.available;
      const specs = [l.cpu, l.ram, l.storage, l.gpu, l.screen].filter(Boolean).join(" • ");
      return `
        <div class="list-card">
          <div class="item-main">
            <div class="item-title-row">
              ${formatSkuTag(l.sku)}
              <span class="item-title">${esc(l.name)}</span>
              <span class="badge ${st.cls}">${st.label}</span>
              <span class="badge badge-neutral">${formatVnd(l.price_vnd)}</span>
            </div>
            <div class="item-meta">${esc(specs || "Chưa điền đủ thông số cấu hình")}</div>
            <div class="item-sub">
              ${esc(l.condition_text || "")}
              ${l.image_count > 0 ? ` • Ảnh: <strong>${l.image_count}</strong> file` : l.image_dir ? ` • Ảnh: <strong>0</strong> file` : " • Chưa gắn ảnh"}
              • Đã đăng ${l.posted_count || 0} lượt
            </div>
          </div>
          <div class="item-actions">
            <select class="select input-sm" onchange="changeLaptopStatus(${l.id}, this.value)" title="Đổi trạng thái">
              <option value="available" ${l.status === "available" ? "selected" : ""}>Đang bán</option>
              <option value="deposited" ${l.status === "deposited" ? "selected" : ""}>Đã cọc</option>
              <option value="sold" ${l.status === "sold" ? "selected" : ""}>Đã bán</option>
            </select>
            ${l.image_dir ? `<button class="btn btn-ghost btn-sm" onclick="openLaptopFolder(${l.id})">Mở ảnh</button>` : ""}
            <button class="btn btn-ghost btn-sm" onclick="openLaptopModal(null, ${l.id})" title="Tạo máy mới giữ nguyên cấu hình, cấp mã ID mới">Nhân bản</button>
            <button class="btn btn-secondary btn-sm" onclick="openLaptopModal(${l.id})">Sửa</button>
            <button class="btn btn-danger-soft btn-sm" onclick="deleteLaptop(${l.id})">Xóa</button>
          </div>
        </div>
      `;
    })
    .join("");
}

// ---------------------------------------------------------------------------
// 3. Groups View
// ---------------------------------------------------------------------------

function renderGroups() {
  const listEl = document.getElementById("groups-list");
  if (state.groups.length === 0) {
    listEl.innerHTML = `<div class="empty-state">Chưa có hội nhóm Facebook nào. Bấm <strong>+ Thêm Hội nhóm</strong> để nhập danh sách nhóm bán laptop của bạn.</div>`;
    return;
  }

  listEl.innerHTML = state.groups
    .map((g) => {
      const cdRemain = Number(g.cooldown_remaining_hours || 0);
      const cdBadge =
        cdRemain > 0
          ? `<span class="badge badge-warn">Nghỉ thêm ${cdRemain}h</span>`
          : `<span class="badge badge-ok">Sẵn sàng</span>`;
      const activeBadge = g.is_active ? "" : `<span class="badge badge-neutral">Tạm tắt</span>`;

      return `
        <div class="list-card">
          <div class="item-main">
            <div class="item-title-row">
              <span class="item-title">${esc(g.name)}</span>
              ${cdBadge}
              ${activeBadge}
              ${g.category ? `<span class="badge badge-neutral">${esc(g.category)}</span>` : ""}
            </div>
            <div class="item-meta">
              Cooldown: <strong>${g.cooldown_hours}h</strong>
              • ${g.requires_approval ? "Cần admin duyệt" : "Đăng trực tiếp"}
              • ${g.allow_price ? "Cho ghi giá" : "Không ghi giá"}
              • ${g.allow_phone_link ? "Cho để SĐT/Link" : "Cấm SĐT/Link"}
            </div>
            <div class="item-sub">
              ${g.notes ? `Lưu ý: ${esc(g.notes)} • ` : ""}
              <a href="${esc(g.url)}" target="_blank" rel="noopener">${esc(g.url)}</a>
            </div>
          </div>
          <div class="item-actions">
            <button class="btn btn-secondary btn-sm" onclick="openGroupModal(${g.id})">Sửa</button>
            <button class="btn btn-danger-soft btn-sm" onclick="deleteGroup(${g.id})">Xóa</button>
          </div>
        </div>
      `;
    })
    .join("");
}

// ---------------------------------------------------------------------------
// 4. Templates & Live Spintax Tester View
// ---------------------------------------------------------------------------

function renderTemplates() {
  const laptopSel = document.getElementById("tester-laptop");
  const groupSel = document.getElementById("tester-group");
  const tplSel = document.getElementById("tester-template");

  const prevL = laptopSel.value;
  const prevG = groupSel.value;
  const prevT = tplSel.value;

  laptopSel.innerHTML =
    state.laptops.length === 0
      ? `<option value="">-- Chưa có laptop --</option>`
      : state.laptops.map((l) => `<option value="${l.id}">${esc(formatLaptopLabel(l))}</option>`).join("");
  groupSel.innerHTML =
    `<option value="">-- Không ràng buộc nhóm --</option>` +
    state.groups.map((g) => `<option value="${g.id}">${esc(g.name)}</option>`).join("");
  tplSel.innerHTML = state.templates.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("");

  if (prevL && [...laptopSel.options].some((o) => o.value === prevL)) laptopSel.value = prevL;
  if (prevG && [...groupSel.options].some((o) => o.value === prevG)) groupSel.value = prevG;
  if (prevT && [...tplSel.options].some((o) => o.value === prevT)) tplSel.value = prevT;

  const listEl = document.getElementById("templates-list");
  listEl.innerHTML = state.templates
    .map(
      (t) => `
      <div class="list-card">
        <div class="item-main">
          <div class="item-title-row">
            <span class="item-title">${esc(t.name)}</span>
            ${t.style ? `<span class="badge badge-neutral">${esc(t.style)}</span>` : ""}
            <span class="badge ${t.is_active ? "badge-ok" : "badge-neutral"}">${t.is_active ? "Đang bật" : "Tắt"}</span>
          </div>
          <div class="item-sub" style="white-space: pre-line; margin-top:6px;">${esc(t.body)}</div>
        </div>
        <div class="item-actions">
          <button class="btn btn-secondary btn-sm" onclick="openTemplateModal(${t.id})">Sửa</button>
          <button class="btn btn-danger-soft btn-sm" onclick="deleteTemplate(${t.id})">Xóa</button>
        </div>
      </div>
    `
    )
    .join("");
}

async function runTemplateTestSpin() {
  const laptopId = document.getElementById("tester-laptop").value;
  const groupId = document.getElementById("tester-group").value;
  const templateId = document.getElementById("tester-template").value;
  if (!laptopId) {
    showToast("Hãy thêm ít nhất 1 Laptop trước để thử tạo nội dung.", "warn");
    return;
  }
  const res = await api("/api/render-preview", {
    method: "POST",
    body: JSON.stringify({
      laptop_id: Number(laptopId),
      group_id: groupId ? Number(groupId) : null,
      template_id: templateId ? Number(templateId) : null,
    }),
  });
  document.getElementById("tester-output").value = res.caption;
  renderWarningsInto(document.getElementById("tester-warnings"), res.warnings);
}

// ---------------------------------------------------------------------------
// 5. Schedule View
// ---------------------------------------------------------------------------

function renderSchedule() {
  const listEl = document.getElementById("schedule-list");
  const nowStr = (state.dashboard && state.dashboard.server_time) || "";
  const filtered = state.schedule.filter((item) => {
    if (state.scheduleFilter === "active") {
      return item.status === "pending" || item.status === "prepared";
    }
    if (state.scheduleFilter === "all") return true;
    return item.status === state.scheduleFilter;
  });

  if (filtered.length === 0) {
    listEl.innerHTML = `<div class="empty-state">Không có lịch nào ở mục này. Bấm <strong>✨ Tạo lịch thông minh</strong> để xếp lịch tự giãn cách.</div>`;
    return;
  }

  listEl.innerHTML = filtered
    .map((item) => {
      const isDue = (item.status === "pending" || item.status === "prepared") && item.scheduled_at <= nowStr;
      return renderScheduleCardHtml(item, isDue);
    })
    .join("");
}

// ---------------------------------------------------------------------------
// 6. History View
// ---------------------------------------------------------------------------

function renderHistory() {
  const listEl = document.getElementById("history-list");
  if (state.history.length === 0) {
    listEl.innerHTML = `<div class="empty-state">Chưa có lịch sử đăng bài nào được ghi nhận.</div>`;
    return;
  }

  listEl.innerHTML = state.history
    .map((h) => {
      const st = STATUS_SCHED_MAP[h.outcome] || { label: h.outcome, cls: "badge-neutral" };
      return `
        <div class="list-card">
          <div class="item-main">
            <div class="item-title-row">
              ${formatSkuTag(h.laptop_sku)}
              <span class="item-title">${esc(h.laptop_name || "Laptop đã xóa")}</span>
              <span class="badge ${st.cls}">${st.label}</span>
              <span class="item-sub" style="margin:0;">${formatDt(h.logged_at)}</span>
            </div>
            <div class="item-meta">Nhóm: <strong>${esc(h.group_name || "Nhóm đã xóa")}</strong></div>
            <div class="item-sub" style="white-space: pre-line;">${esc((h.caption_snapshot || "").slice(0, 200))}${(h.caption_snapshot || "").length > 200 ? "..." : ""}</div>
            ${h.post_url ? `<div class="item-sub">Link bài: <a href="${esc(h.post_url)}" target="_blank" rel="noopener">${esc(h.post_url)}</a></div>` : ""}
          </div>
          <div class="item-actions">
            <button class="btn btn-danger-soft btn-sm" onclick="deleteHistory(${h.id})">Xóa log</button>
          </div>
        </div>
      `;
    })
    .join("");
}

// ---------------------------------------------------------------------------
// 7. Settings View
// ---------------------------------------------------------------------------

function renderSettings() {
  const s = state.settings;
  if (!s) return;
  document.getElementById("set-daily-limit").value = s.daily_post_limit || "8";
  document.getElementById("set-min-interval").value = s.min_interval_minutes || "12";
  document.getElementById("set-default-cooldown").value = s.default_cooldown_hours || "48";
  document.getElementById("set-sensitive-words").value = s.global_sensitive_words || "";
  document.getElementById("set-toast-enabled").checked = s.windows_toast_enabled === "1";
  document.getElementById("set-sound-enabled").checked = s.sound_alert_enabled === "1";
  document.getElementById("set-telegram-enabled").checked = s.telegram_enabled === "1";
  document.getElementById("set-telegram-token").value = s.telegram_bot_token || "";
  document.getElementById("set-telegram-chat-id").value = s.telegram_chat_id || "";
  const allowRegEl = document.getElementById("set-allow-registration");
  if (allowRegEl) allowRegEl.checked = s.allow_registration === "1";
}

// ---------------------------------------------------------------------------
// Right Assistant Panel (1-Click Chuẩn bị)
// ---------------------------------------------------------------------------

function renderWarningsInto(el, warnings) {
  if (!warnings || warnings.length === 0) {
    el.innerHTML = `<div class="warning-box ok">✓ An toàn — Nội dung và thời gian đều phù hợp quy tắc nhóm.</div>`;
    return;
  }
  el.innerHTML = warnings
    .map((w) => `<div class="warning-box ${esc(w.level || "info")}">${esc(w.message)}</div>`)
    .join("");
}

function renderAssistantPanel() {
  const bodyEl = document.getElementById("assistant-body");
  const badgeEl = document.getElementById("assistant-status-badge");
  const item = state.schedule.find((s) => s.id === state.selectedScheduleId);

  if (!item) {
    badgeEl.className = "badge badge-neutral";
    badgeEl.textContent = "Chưa chọn bài";
    bodyEl.innerHTML = `
      <div class="empty-state">
        Chọn một lịch đăng bên trái để kiểm tra an toàn, xào nội dung và bấm <strong>1-Click Chuẩn bị</strong>.
      </div>
    `;
    return;
  }

  const st = STATUS_SCHED_MAP[item.status] || { label: item.status, cls: "badge-neutral" };
  badgeEl.className = `badge ${st.cls}`;
  badgeEl.textContent = st.label;

  const cloudPhotos = item.cloud_photos || [];
  const localOnlyImages = (item.images || []).filter(
    (fn) => !cloudPhotos.some((cp) => cp.filename === fn)
  );
  const totalPhotoCount = cloudPhotos.length + localOnlyImages.length;

  const imagesHtml =
    totalPhotoCount > 0
      ? `
        <div class="thumb-strip">
          ${cloudPhotos
            .slice(0, 8)
            .map(
              (cp) => `
              <div class="thumb-cloud-item">
                <a href="${esc(cp.url)}" target="_blank" rel="noopener" title="Xem ảnh gốc: ${esc(cp.filename)}">
                  <img src="${esc(cp.url)}" alt="${esc(cp.filename)}" />
                </a>
                <a class="thumb-dl-link" href="${esc(cp.url)}?download=1" download="${esc(cp.filename)}">Tải ảnh</a>
              </div>
            `
            )
            .join("")}
          ${localOnlyImages
            .slice(0, Math.max(0, 8 - cloudPhotos.length))
            .map(
              (fn) =>
                `<img src="/api/laptops/${item.laptop_id}/images/${encodeURIComponent(fn)}" alt="${esc(fn)}" title="${esc(fn)}" />`
            )
            .join("")}
        </div>
        <div class="item-sub" style="margin-top:2px;">Mẹo: Đổi thứ tự chọn ảnh giữa các nhóm để bài tự nhiên hơn.</div>
      `
      : `<div class="item-sub">Chưa có ảnh cho máy này. Hãy chọn hoặc tải ảnh trong mục Kho Laptop.</div>`;

  const isCloud = Boolean(state.auth && state.auth.cloud_runtime);
  const prepBtnLabel = isCloud
    ? "1-Click Chuẩn bị (Copy bài • Mở Group)"
    : "1-Click Chuẩn bị (Copy • Mở ảnh • Mở Group)";

  bodyEl.innerHTML = `
    <div class="assistant-meta-box">
      <div class="title" style="display:flex; align-items:center; gap:6px; flex-wrap:wrap;">
        ${formatSkuTag(item.laptop_sku)}
        <span>${esc(item.laptop_name)}</span>
      </div>
      <div class="sub">Nhóm: <strong>${esc(item.group_name)}</strong></div>
      <div class="sub">Giờ hẹn: <strong>${formatDt(item.scheduled_at)}</strong> • Giá: <strong>${formatVnd(item.laptop_price)}</strong></div>
      ${item.group_notes ? `<div class="sub" style="color:var(--warn-text);">Lưu ý nhóm: ${esc(item.group_notes)}</div>` : ""}
    </div>

    <div>
      <div class="section-heading" style="margin-bottom:6px;">
        <span class="field-label" style="margin:0;">Kiểm tra an toàn & Luật nhóm</span>
        <button class="btn btn-ghost btn-sm" onclick="recheckAssistantCaption(${item.id}, ${item.laptop_id}, ${item.group_id})">Kiểm tra lại</button>
      </div>
      <div id="assistant-warnings" class="warning-list"></div>
    </div>

    <div>
      <div class="section-heading" style="margin-bottom:6px;">
        <span class="field-label" style="margin:0;">Nội dung sẽ copy</span>
        <button class="btn btn-secondary btn-sm" onclick="spinSchedule(${item.id})">↻ Xào lại biến thể</button>
      </div>
      <textarea id="assistant-caption" class="textarea" rows="9">${esc(item.prepared_caption || "")}</textarea>
    </div>

    <div>
      <div class="section-heading" style="margin-bottom:6px;">
        <span class="field-label" style="margin:0;">Ảnh máy (${totalPhotoCount})</span>
        ${!isCloud && item.image_dir ? `<button class="btn btn-ghost btn-sm" onclick="openLaptopFolder(${item.laptop_id})">Mở thư mục</button>` : ""}
      </div>
      ${imagesHtml}
    </div>

    <button class="btn btn-primary btn-lg" onclick="prepareSchedule(${item.id})">
      ${prepBtnLabel}
    </button>

    <hr class="divider" />

    <div>
      <label class="field-label">Sau khi bạn bấm Đăng trên Facebook:</label>
      <input type="text" id="assistant-post-url" class="input" style="margin-bottom:8px;" placeholder="Dán link bài vừa đăng (không bắt buộc)..." value="${esc(item.post_url || "")}" />
      <div class="complete-actions">
        <button class="btn btn-secondary btn-sm" onclick="completeSchedule(${item.id}, 'posted')">✓ Đã đăng xong</button>
        <button class="btn btn-ghost btn-sm" onclick="completeSchedule(${item.id}, 'awaiting_approval')">⏳ Chờ duyệt</button>
      </div>
      <button class="btn btn-ghost btn-sm" style="width:100%; margin-top:6px;" onclick="completeSchedule(${item.id}, 'skipped')">Bỏ qua lượt này</button>
    </div>
  `;

  renderWarningsInto(document.getElementById("assistant-warnings"), item.warnings || []);
}

// ---------------------------------------------------------------------------
// Core Actions
// ---------------------------------------------------------------------------

function selectScheduleItem(id) {
  state.selectedScheduleId = id;
  renderCurrentView();
  renderAssistantPanel();
}

async function spinSchedule(id) {
  try {
    const res = await api(`/api/schedule/${id}/spin`, {
      method: "POST",
      body: JSON.stringify({}),
    });
    showToast("Đã tạo biến thể nội dung mới!", "ok");
    await refreshAll();
    state.selectedScheduleId = id;
    renderAssistantPanel();
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function recheckAssistantCaption(schedId, laptopId, groupId) {
  const textarea = document.getElementById("assistant-caption");
  if (!textarea) return;
  try {
    const caption = textarea.value;
    await api(`/api/schedule/${schedId}`, {
      method: "PUT",
      body: JSON.stringify({ prepared_caption: caption }),
    });
    const preview = await api("/api/render-preview", {
      method: "POST",
      body: JSON.stringify({ laptop_id: laptopId, group_id: groupId, custom_caption: caption }),
    });
    renderWarningsInto(document.getElementById("assistant-warnings"), preview.warnings);
    showToast("Đã lưu nội dung và kiểm tra an toàn.", "ok");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function prepareSchedule(id) {
  try {
    const textarea = document.getElementById("assistant-caption");
    const captionOverride =
      state.selectedScheduleId === id && textarea ? textarea.value : null;

    const res = await api(`/api/schedule/${id}/prepare`, {
      method: "POST",
      body: JSON.stringify({
        open_explorer: true,
        copy_clipboard: true,
        caption_override: captionOverride,
      }),
    });

    const browserCopied = await copyTextBrowser(res.caption);
    if (res.group_url) {
      window.open(res.group_url, "_blank", "noopener");
    }

    const parts = [];
    parts.push(res.clipboard_ok || browserCopied ? "Đã copy bài" : "Chưa copy tự động được");
    if (res.explorer_ok) parts.push("Đã mở thư mục ảnh");
    else if (res.cloud_runtime && (res.cloud_photos || []).length > 0) parts.push("Sẵn sàng tải ảnh ở khung trợ lý");
    parts.push("Đã mở tab Group");

    showToast(parts.join(" • "), "ok");
    state.selectedScheduleId = id;
    await refreshAll();
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function completeSchedule(id, outcome) {
  try {
    const urlInput = document.getElementById("assistant-post-url");
    const captionEl = document.getElementById("assistant-caption");
    await api(`/api/schedule/${id}/complete`, {
      method: "POST",
      body: JSON.stringify({
        outcome,
        post_url: urlInput ? urlInput.value.trim() : "",
        caption_override: captionEl ? captionEl.value : null,
      }),
    });
    const labels = { posted: "Đã ghi nhận: Đã đăng!", awaiting_approval: "Đã ghi nhận: Chờ duyệt.", skipped: "Đã bỏ qua lượt đăng." };
    showToast(labels[outcome] || "Đã cập nhật.", "ok");
    state.selectedScheduleId = null;
    await refreshAll();
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function deleteSchedule(id) {
  if (!confirm("Xóa lịch đăng này khỏi hàng đợi?")) return;
  try {
    await api(`/api/schedule/${id}`, { method: "DELETE" });
    if (state.selectedScheduleId === id) state.selectedScheduleId = null;
    await refreshAll();
    showToast("Đã xóa lịch đăng.");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function changeLaptopStatus(id, status) {
  try {
    await api(`/api/laptops/${id}`, {
      method: "PUT",
      body: JSON.stringify({ status }),
    });
    await refreshAll();
    showToast("Đã cập nhật trạng thái laptop.", "ok");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function openLaptopFolder(id) {
  try {
    const res = await api(`/api/laptops/${id}/open-folder`, { method: "POST" });
    showToast(res.message, res.ok ? "ok" : "warn");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function deleteLaptop(id) {
  if (!confirm("Xóa laptop này khỏi kho?")) return;
  try {
    await api(`/api/laptops/${id}`, { method: "DELETE" });
    await refreshAll();
    showToast("Đã xóa laptop.");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function deleteGroup(id) {
  if (!confirm("Xóa hội nhóm này?")) return;
  try {
    await api(`/api/groups/${id}`, { method: "DELETE" });
    await refreshAll();
    showToast("Đã xóa hội nhóm.");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function deleteTemplate(id) {
  if (!confirm("Xóa mẫu bài viết này?")) return;
  try {
    await api(`/api/templates/${id}`, { method: "DELETE" });
    await refreshAll();
    showToast("Đã xóa mẫu bài viết.");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function deleteHistory(id) {
  if (!confirm("Xóa bản ghi lịch sử này?")) return;
  try {
    await api(`/api/history/${id}`, { method: "DELETE" });
    await refreshAll();
    showToast("Đã xóa log.");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function seedDemo() {
  try {
    await api("/api/demo/seed", { method: "POST" });
    await refreshAll();
    showToast("Đã tạo dữ liệu mẫu để bạn dùng thử ngay!", "ok");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

// ---------------------------------------------------------------------------
// Modals
// ---------------------------------------------------------------------------

function openModal(title, bodyHtml, footerHtml) {
  document.getElementById("modal-title").textContent = title;
  document.getElementById("modal-body").innerHTML = bodyHtml;
  document.getElementById("modal-footer").innerHTML = footerHtml;
  document.getElementById("modal-backdrop").classList.add("open");
}

function closeModal() {
  document.getElementById("modal-backdrop").classList.remove("open");
}

function flattenComboItems(optionsOrGroups) {
  const flat = [];
  for (const entry of optionsOrGroups) {
    if (typeof entry === "string") flat.push(entry);
    else if (entry && Array.isArray(entry.items)) flat.push(...entry.items);
  }
  return flat;
}

function renderComboOptionsHtml(optionsOrGroups, selectedValue, emptyLabel) {
  let html = `<option value="">${esc(emptyLabel)}</option>`;
  for (const entry of optionsOrGroups) {
    if (typeof entry === "string") {
      html += `<option value="${esc(entry)}" ${selectedValue === entry ? "selected" : ""}>${esc(entry)}</option>`;
    } else if (entry && Array.isArray(entry.items)) {
      html += `<optgroup label="${esc(entry.label)}">`;
      for (const item of entry.items) {
        html += `<option value="${esc(item)}" ${selectedValue === item ? "selected" : ""}>${esc(item)}</option>`;
      }
      html += `</optgroup>`;
    }
  }
  html += `<option value="${CUSTOM_OPT}" ${selectedValue === CUSTOM_OPT ? "selected" : ""}>-- Tự nhập khác... --</option>`;
  return html;
}

function renderComboField(field, label, optionsOrGroups, currentValue, placeholder, opts = {}) {
  const val = (currentValue || "").trim();
  const flat = flattenComboItems(optionsOrGroups);
  const isCustom = Boolean(val && !flat.includes(val));
  const selected = isCustom ? CUSTOM_OPT : val;
  const emptyLabel = opts.emptyLabel || `-- Chọn ${label.replace(/\s*\*$/, "")} --`;

  return `
    <div class="${opts.fullWidth ? "form-full" : ""}">
      <label class="field-label">${esc(label)}</label>
      <div class="combo-stack">
        <select class="select" id="sel-${field}" ${opts.required ? "required" : ""} onchange="handleComboSelectChange('${field}')">
          ${renderComboOptionsHtml(optionsOrGroups, selected, emptyLabel)}
        </select>
        <input
          type="text"
          class="input ${isCustom ? "" : "custom-input-hidden"}"
          id="custom-${field}"
          value="${esc(isCustom ? val : "")}"
          placeholder="${esc(placeholder)}"
        />
      </div>
    </div>
  `;
}

function handleComboSelectChange(field) {
  const sel = document.getElementById(`sel-${field}`);
  const custom = document.getElementById(`custom-${field}`);
  if (!sel || !custom) return;
  const isCustom = sel.value === CUSTOM_OPT;
  custom.classList.toggle("custom-input-hidden", !isCustom);
  if (isCustom) {
    custom.focus();
  }
  if (field === "brand") {
    updateModelDropdownForBrand(sel.value === CUSTOM_OPT ? "" : sel.value);
  }
}

function updateModelDropdownForBrand(brand, initialModel = null) {
  const selName = document.getElementById("sel-name");
  const customName = document.getElementById("custom-name");
  if (!selName || !customName) return;

  const currentTypedOrSelected =
    initialModel !== null
      ? initialModel.trim()
      : selName.value === CUSTOM_OPT
      ? customName.value.trim()
      : selName.value;

  const models =
    brand && BRAND_MODELS[brand]
      ? BRAND_MODELS[brand]
      : Object.values(BRAND_MODELS).flat();

  const isCustom = Boolean(currentTypedOrSelected && !models.includes(currentTypedOrSelected));
  const selected = isCustom ? CUSTOM_OPT : currentTypedOrSelected;

  selName.innerHTML = renderComboOptionsHtml(models, selected, "-- Chọn Tên máy --");
  customName.classList.toggle("custom-input-hidden", !isCustom);
  if (isCustom) {
    customName.value = currentTypedOrSelected;
  }
}

function readComboValue(field) {
  const sel = document.getElementById(`sel-${field}`);
  const custom = document.getElementById(`custom-${field}`);
  if (!sel) return "";
  if (sel.value === CUSTOM_OPT) {
    return custom ? custom.value.trim() : "";
  }
  return sel.value.trim();
}

function splitStorageValue(storageStr) {
  const parts = (storageStr || "")
    .split("+")
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 0) return { ssd: "", hdd: "" };
  if (parts.length === 1) {
    if (/\bhdd\b/i.test(parts[0]) && !/\bssd|nvme\b/i.test(parts[0])) {
      return { ssd: "", hdd: parts[0] };
    }
    return { ssd: parts[0], hdd: "" };
  }
  return { ssd: parts[0], hdd: parts.slice(1).join(" + ") };
}

function openLaptopModal(id = null, cloneFromId = null) {
  const source = id
    ? state.laptops.find((l) => l.id === id)
    : cloneFromId
    ? state.laptops.find((l) => l.id === cloneFromId)
    : null;
  const laptop = source ? { ...source } : {};
  const isClone = Boolean(!id && cloneFromId && source);
  const initialSku = id ? laptop.sku || "" : suggestNextSku();
  if (isClone) {
    laptop.image_dir = "";
    laptop.status = "available";
  }

  const brands = Object.keys(BRAND_MODELS);
  const initialBrand = (laptop.brand || "").trim();
  const initialModels =
    initialBrand && BRAND_MODELS[initialBrand]
      ? BRAND_MODELS[initialBrand]
      : Object.values(BRAND_MODELS).flat();
  const parsedStorage = splitStorageValue(laptop.storage || "");

  openModal(
    id ? "Chỉnh sửa thông tin Laptop" : isClone ? "Nhân bản Laptop (Cấp mã mới)" : "Thêm Laptop mới",
    `
      <form id="form-laptop" class="form-grid">
        <div>
          <label class="field-label">Mã máy / ID phân biệt (để trống sẽ tự cấp)</label>
          <input class="input" id="laptop-sku-input" name="sku" value="${esc(initialSku)}" data-auto-sku="${id ? "" : esc(initialSku)}" placeholder="VD: LT-001 hoặc 4 số cuối Serial" style="font-family: Consolas, monospace; font-weight: 600;" />
          <div class="field-hint">Tự sinh theo thứ tự (tự tránh trùng nếu giữ nguyên/để trống) hoặc nhập Serial riêng.</div>
        </div>
        <div>
          <label class="field-label">Trạng thái</label>
          <select class="select" name="status">
            <option value="available" ${(laptop.status || "available") === "available" ? "selected" : ""}>Đang bán</option>
            <option value="deposited" ${laptop.status === "deposited" ? "selected" : ""}>Đã cọc</option>
            <option value="sold" ${laptop.status === "sold" ? "selected" : ""}>Đã bán</option>
          </select>
        </div>

        ${renderComboField("brand", "1. Hãng laptop", brands, laptop.brand || "", "Nhập tên hãng khác...", { emptyLabel: "-- Chọn Hãng --" })}
        ${renderComboField("name", "2. Tên máy *", initialModels, laptop.name || "", "VD: ThinkPad T490s / Latitude 7320...", { required: true, emptyLabel: "-- Chọn Tên máy --" })}

        <div>
          <label class="field-label">Giá bán (VNĐ)</label>
          <input type="number" min="0" step="100000" class="input" id="laptop-price-input" name="price_vnd" value="${esc(laptop.price_vnd ?? 0)}" oninput="updateLaptopPriceHint()" />
          <div class="field-hint" id="laptop-price-hint">= ${formatVnd(laptop.price_vnd ?? 0)}</div>
        </div>
        ${renderComboField("warranty", "Bảo hành", WARRANTY_OPTIONS, laptop.warranty || "", "VD: Bao test 15 ngày, BH 6 tháng...")}

        ${renderComboField("cpu", "CPU", CPU_GROUPS, laptop.cpu || "", "VD: Intel Core i7-1365U...")}
        ${renderComboField("ram", "RAM", RAM_GROUPS, laptop.ram || "", "VD: 16GB DDR4 3200MHz...")}

        ${renderComboField("ssd", "Ổ cứng SSD", SSD_GROUPS, parsedStorage.ssd, "VD: 512GB NVMe Gen 4...", { emptyLabel: "-- Không có SSD / Chọn SSD --" })}
        ${renderComboField("hdd", "Ổ HDD / Ổ phụ", HDD_GROUPS, parsedStorage.hdd, "VD: 1TB HDD / 512GB SSD phụ...", { emptyLabel: "-- Không có HDD / Ổ phụ --" })}

        ${renderComboField("gpu", "Card đồ họa (GPU)", GPU_GROUPS, laptop.gpu || "", "VD: RTX 3070 8GB...", { emptyLabel: "-- Để trống / Onboard mặc định --" })}
        ${renderComboField("screen", "Màn hình", SCREEN_GROUPS, laptop.screen || "", "VD: 15.6 inch IPS 120Hz...")}

        ${renderComboField("condition_text", "Tình trạng máy & Pin", CONDITION_OPTIONS, laptop.condition_text || "", "VD: Đẹp 98%, pin 4h...", { fullWidth: true })}

        <div>
          <label class="field-label">Khu vực giao dịch</label>
          <input class="input" list="location-datalist" name="location" value="${esc(laptop.location || "")}" placeholder="Cầu Giấy, Hà Nội..." />
          <datalist id="location-datalist">
            ${LOCATION_SUGGESTIONS.map((loc) => `<option value="${esc(loc)}"></option>`).join("")}
          </datalist>
        </div>
        <div>
          <label class="field-label">Thông tin liên hệ</label>
          <input class="input" name="contact_note" value="${esc(laptop.contact_note || "")}" placeholder="Inbox trực tiếp hoặc Zalo: 09xx..." />
        </div>

        <div class="form-full">
          <label class="field-label">Điểm nổi bật (tùy chọn)</label>
          <input class="input" name="highlights" value="${esc(laptop.highlights || "")}" placeholder="Nhẹ 1.1kg, phím gõ êm, sạc zin..." />
        </div>

        <div class="form-full">
          <label class="field-label">Ảnh máy (lưu trên đám mây để xem mọi nơi)</label>
          <input type="hidden" id="laptop-id-hidden" value="${id || ""}" />
          <input type="hidden" id="laptop-photo-batch-key" value="" />
          <input class="input" id="laptop-image-dir" name="image_dir" value="${esc(laptop.image_dir || "")}" placeholder="${state.auth && state.auth.cloud_runtime ? "Tùy chọn ghi chú đường dẫn thư mục..." : "Tự động điền khi chọn ảnh, hoặc dán đường dẫn D:\\AnhLaptop\\..."}" onchange="refreshModalImagesPreview()" />
          <input type="file" id="laptop-photo-files" multiple accept="image/jpeg,image/png,image/webp,image/*" style="display:none;" onchange="uploadSelectedLaptopPhotos(this)" />
          <div class="photo-actions-row">
            <button type="button" class="btn btn-primary btn-sm" id="btn-upload-photos" onclick="document.getElementById('laptop-photo-files').click()">+ Chọn ảnh từ máy...</button>
            ${!(state.auth && state.auth.cloud_runtime) ? `<button type="button" class="btn btn-secondary btn-sm" id="btn-browse-folder" onclick="browseFolderInto('laptop-image-dir')">Chọn thư mục...</button>` : ""}
            <button type="button" class="btn btn-ghost btn-sm" onclick="refreshModalImagesPreview()">Làm mới xem trước</button>
          </div>
          <div id="modal-image-preview"></div>
        </div>
        <div id="laptop-form-error" class="field-hint" style="display: none; grid-column: 1 / -1; color: #b91c1c; background: #fef2f2; border: 1px solid #fecaca; border-radius: 8px; padding: 8px 10px; font-weight: 500;"></div>
      </form>
    `,
    `
      <button type="button" class="btn btn-ghost" onclick="closeModal()">Hủy</button>
      <button type="button" id="btn-save-laptop" class="btn btn-primary" onclick="saveLaptopModal(${id || "null"})">${id ? "Lưu thay đổi" : "Thêm Laptop"}</button>
    `
  );

  if (initialBrand && !brands.includes(initialBrand)) {
    const brandSel = document.getElementById("sel-brand");
    const brandCustom = document.getElementById("custom-brand");
    if (brandSel && brandCustom) {
      brandSel.value = CUSTOM_OPT;
      brandCustom.classList.remove("custom-input-hidden");
      brandCustom.value = initialBrand;
    }
  }
  refreshModalImagesPreview(id && source ? source.cloud_photos || [] : null);
}

function updateLaptopPriceHint() {
  const input = document.getElementById("laptop-price-input");
  const hint = document.getElementById("laptop-price-hint");
  if (!input || !hint) return;
  hint.textContent = `= ${formatVnd(input.value)}`;
}

async function refreshModalImagesPreview(cachedCloudPhotos = null) {
  const dirInput = document.getElementById("laptop-image-dir");
  const idInput = document.getElementById("laptop-id-hidden");
  const batchInput = document.getElementById("laptop-photo-batch-key");
  const container = document.getElementById("modal-image-preview");
  if (!container) return;

  const laptopId = idInput && idInput.value ? Number(idInput.value) : null;
  const batchKey = batchInput ? batchInput.value.trim() : "";
  const path = dirInput ? dirInput.value.trim() : "";

  try {
    let cloudPhotos = [];
    if (Array.isArray(cachedCloudPhotos)) {
      cloudPhotos = cachedCloudPhotos;
    } else if (laptopId) {
      const pRes = await api(`/api/laptops/${laptopId}/photos`);
      cloudPhotos = pRes.cloud_photos || [];
    } else if (batchKey) {
      const pRes = await api(`/api/utils/pending-photos?batch_key=${encodeURIComponent(batchKey)}`);
      cloudPhotos = pRes.cloud_photos || [];
    }

    let localImages = [];
    let folderExists = false;
    if (path && !(state.auth && state.auth.cloud_runtime)) {
      const fRes = await api(`/api/utils/folder-images?path=${encodeURIComponent(path)}`);
      folderExists = fRes.exists;
      localImages = (fRes.images || []).filter(
        (fn) => !cloudPhotos.some((cp) => cp.filename === fn)
      );
    }

    const total = cloudPhotos.length + localImages.length;
    if (total === 0) {
      if (path && !folderExists && !(state.auth && state.auth.cloud_runtime)) {
        container.innerHTML = `<div class="field-hint" style="color:var(--warn-text);">Chưa có ảnh đám mây và không tìm thấy thư mục: ${esc(path)}</div>`;
      } else {
        container.innerHTML = `<div class="field-hint">Chưa có ảnh. Bấm <strong>+ Chọn ảnh từ máy...</strong> để tải ảnh lên (tự nén nhẹ và lưu bền vững trên đám mây).</div>`;
      }
      return;
    }

    container.innerHTML = `
      <div class="field-hint" style="color:var(--ok-text); margin-top:6px;">Đã lưu <strong>${total}</strong> ảnh sẵn sàng cho máy này:</div>
      <div class="modal-thumb-grid">
        ${cloudPhotos
          .map(
            (cp) => `
          <div class="modal-thumb-card" title="${esc(cp.filename)}">
            <img src="${esc(cp.url)}" alt="${esc(cp.filename)}" />
            <button type="button" class="modal-thumb-del" title="Xóa ảnh này" onclick="deleteCloudPhoto(${cp.id})">✕</button>
          </div>
        `
          )
          .join("")}
        ${localImages
          .map(
            (fn) => `
          <div class="modal-thumb-card" title="${esc(fn)}">
            <img src="/api/utils/preview-image?path=${encodeURIComponent(path)}&filename=${encodeURIComponent(fn)}" alt="${esc(fn)}" />
            <button type="button" class="modal-thumb-del" title="Xóa ảnh này" onclick="deleteModalImage('${esc(fn)}')">✕</button>
          </div>
        `
          )
          .join("")}
      </div>
    `;
  } catch (err) {
    container.innerHTML = `<div class="field-hint" style="color:var(--danger-text);">${esc(err.message)}</div>`;
  }
}

async function compressImageForUpload(file) {
  if (!file || !file.type || !file.type.startsWith("image/") || file.size <= 320 * 1024) {
    return file;
  }
  return new Promise((resolve) => {
    const img = new Image();
    const objUrl = URL.createObjectURL(file);
    img.onload = () => {
      try {
        const maxSide = 1440;
        let w = img.width;
        let h = img.height;
        if (w > maxSide || h > maxSide) {
          if (w >= h) {
            h = Math.round((h * maxSide) / w);
            w = maxSide;
          } else {
            w = Math.round((w * maxSide) / h);
            h = maxSide;
          }
        }
        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        ctx.drawImage(img, 0, 0, w, h);
        canvas.toBlob(
          (blob) => {
            URL.revokeObjectURL(objUrl);
            if (!blob || blob.size >= file.size) {
              resolve(file);
              return;
            }
            const base = file.name.replace(/\.[^.]+$/, "") || "photo";
            resolve(new File([blob], `${base}.jpg`, { type: "image/jpeg" }));
          },
          "image/jpeg",
          0.84
        );
      } catch {
        URL.revokeObjectURL(objUrl);
        resolve(file);
      }
    };
    img.onerror = () => {
      URL.revokeObjectURL(objUrl);
      resolve(file);
    };
    img.src = objUrl;
  });
}

async function uploadSelectedLaptopPhotos(fileInput) {
  if (!fileInput || !fileInput.files || fileInput.files.length === 0) return;
  const dirInput = document.getElementById("laptop-image-dir");
  const skuInput = document.getElementById("laptop-sku-input");
  const idInput = document.getElementById("laptop-id-hidden");
  const batchInput = document.getElementById("laptop-photo-batch-key");
  const uploadBtn = document.getElementById("btn-upload-photos");
  const laptopName = readComboValue("name") || "laptop";

  if (uploadBtn) {
    uploadBtn.disabled = true;
    uploadBtn.textContent = "Đang nén & tải ảnh...";
  }

  try {
    const formData = new FormData();
    for (const rawFile of fileInput.files) {
      const processed = await compressImageForUpload(rawFile);
      formData.append("files", processed, processed.name);
    }
    if (idInput && idInput.value) formData.append("laptop_id", idInput.value);
    if (batchInput && batchInput.value) formData.append("batch_key", batchInput.value);
    formData.append("laptop_name", laptopName);
    formData.append("laptop_sku", skuInput ? skuInput.value.trim() : "");
    formData.append("existing_dir", dirInput ? dirInput.value.trim() : "");

    const res = await fetch("/api/laptops/upload-images", {
      method: "POST",
      credentials: "same-origin",
      body: formData,
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.detail || "Không thể tải ảnh lên.");
    }
    if (batchInput && data.batch_key) batchInput.value = data.batch_key;
    if (dirInput && data.image_dir) dirInput.value = data.image_dir;
    fileInput.value = "";
    await refreshModalImagesPreview();
    showToast(`Đã lưu ${data.uploaded_count} ảnh thành công!`, "ok");
  } catch (err) {
    showToast(err.message, "warn");
  } finally {
    if (uploadBtn) {
      uploadBtn.disabled = false;
      uploadBtn.textContent = "+ Chọn ảnh từ máy...";
    }
  }
}

async function deleteCloudPhoto(photoId) {
  try {
    await api(`/api/photos/${photoId}`, { method: "DELETE" });
    await refreshModalImagesPreview();
    showToast("Đã xóa ảnh.");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function deleteModalImage(filename) {
  const dirInput = document.getElementById("laptop-image-dir");
  if (!dirInput || !dirInput.value.trim()) return;
  try {
    await api("/api/laptops/delete-image", {
      method: "POST",
      body: JSON.stringify({ image_dir: dirInput.value.trim(), filename }),
    });
    await refreshModalImagesPreview();
    showToast("Đã xóa ảnh khỏi thư mục.");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

async function browseFolderInto(inputId) {
  const btn = document.getElementById("btn-browse-folder");
  const prevText = btn ? btn.textContent : "";
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Đang mở hộp thoại...";
  }
  try {
    const res = await api("/api/utils/browse-folder", { method: "POST" });
    if (res.path) {
      document.getElementById(inputId).value = res.path;
      await refreshModalImagesPreview();
      const cnt = (res.images || []).length;
      showToast(`Đã chọn thư mục (${cnt} ảnh).`, "ok");
    } else if (res.message) {
      showToast(res.message, "warn");
    } else {
      showToast("Đã hủy chọn thư mục.");
    }
  } catch (err) {
    showToast(err.message, "warn");
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = prevText || "Chọn thư mục...";
    }
  }
}

async function saveLaptopModal(id) {
  const form = document.getElementById("form-laptop");
  const errBox = document.getElementById("laptop-form-error");
  const saveBtn = document.getElementById("btn-save-laptop");
  if (saveBtn && saveBtn.disabled) return;
  if (errBox) {
    errBox.style.display = "none";
    errBox.textContent = "";
  }
  const showFormError = (msg) => {
    if (errBox) {
      errBox.textContent = msg;
      errBox.style.display = "block";
    }
    showToast(msg, "warn");
  };

  const nameVal = readComboValue("name");
  if (!nameVal) {
    showFormError("Vui lòng chọn hoặc nhập Tên máy.");
    const customName = document.getElementById("custom-name");
    const selName = document.getElementById("sel-name");
    if (selName && selName.value === CUSTOM_OPT && customName) customName.focus();
    else if (selName) selName.focus();
    return;
  }
  const fd = new FormData(form);
  const payload = Object.fromEntries(fd.entries());
  const skuInput = document.getElementById("laptop-sku-input");
  const autoSuggestedSku = (skuInput?.dataset?.autoSku || "").trim().toUpperCase();
  payload.sku = (payload.sku || "").trim().toUpperCase();
  if (id && !payload.sku) {
    showFormError("Vui lòng nhập Mã máy / SKU khi chỉnh sửa.");
    if (skuInput) skuInput.focus();
    return;
  }
  payload.auto_sku = !id && (!payload.sku || (autoSuggestedSku !== "" && payload.sku === autoSuggestedSku));

  const rawPrice = String(payload.price_vnd ?? "").trim();
  const parsedPrice = rawPrice === "" ? 0 : Number(rawPrice.replace(/[.,\s]/g, ""));
  if (!Number.isFinite(parsedPrice) || parsedPrice < 0) {
    showFormError("Giá bán không hợp lệ (chỉ nhập số >= 0).");
    return;
  }
  payload.price_vnd = Math.round(parsedPrice);

  payload.brand = readComboValue("brand");
  payload.name = nameVal;
  payload.cpu = readComboValue("cpu");
  payload.ram = readComboValue("ram");
  const ssdVal = readComboValue("ssd");
  const hddVal = readComboValue("hdd");
  payload.storage = [ssdVal, hddVal].filter(Boolean).join(" + ");
  payload.gpu = readComboValue("gpu");
  payload.screen = readComboValue("screen");
  payload.warranty = readComboValue("warranty");
  payload.condition_text = readComboValue("condition_text");
  const batchInput = document.getElementById("laptop-photo-batch-key");
  payload.photo_batch_key = batchInput ? batchInput.value.trim() : "";

  const originalBtnText = saveBtn ? saveBtn.textContent : "";
  if (saveBtn) {
    saveBtn.disabled = true;
    saveBtn.textContent = "Đang lưu...";
  }
  try {
    if (id) {
      await api(`/api/laptops/${id}`, { method: "PUT", body: JSON.stringify(payload), timeoutMs: 30000 });
      showToast("Đã cập nhật thông tin laptop.", "ok");
    } else {
      const created = await api("/api/laptops", { method: "POST", body: JSON.stringify(payload), timeoutMs: 30000 });
      showToast(`Đã thêm laptop ${created?.sku || ""} vào kho.`.trim(), "ok");
    }
    closeModal();
    await refreshAll();
  } catch (err) {
    showFormError(`Lỗi lưu máy: ${(err && err.message) || "Không thể lưu thông tin laptop."}`);
  } finally {
    if (saveBtn) {
      saveBtn.disabled = false;
      saveBtn.textContent = originalBtnText;
    }
  }
}

function openGroupModal(id = null) {
  const g = id ? state.groups.find((x) => x.id === id) : {};
  openModal(
    id ? "Chỉnh sửa Hội nhóm" : "Thêm Hội nhóm Facebook",
    `
      <form id="form-group" class="form-grid">
        <div class="form-full">
          <label class="field-label">Tên nhóm *</label>
          <input required class="input" name="name" value="${esc(g.name || "")}" placeholder="VD: Chợ Laptop Cũ Hà Nội" />
        </div>
        <div class="form-full">
          <label class="field-label">Link Group Facebook *</label>
          <input required class="input" name="url" value="${esc(g.url || "https://www.facebook.com/groups/")}" />
        </div>
        <div>
          <label class="field-label">Phân khúc</label>
          <input class="input" name="category" value="${esc(g.category || "")}" placeholder="Văn phòng, Gaming, Khu vực..." />
        </div>
        <div>
          <label class="field-label">Thời gian nghỉ tối thiểu (giờ)</label>
          <input type="number" min="0" max="720" class="input" name="cooldown_hours" value="${esc(g.cooldown_hours ?? 48)}" />
        </div>
        <div class="form-full" style="display:flex; gap:16px; flex-wrap:wrap;">
          <label class="checkbox-row"><input type="checkbox" name="requires_approval" ${g.requires_approval ? "checked" : ""} /> Cần admin duyệt bài</label>
          <label class="checkbox-row"><input type="checkbox" name="allow_price" ${g.allow_price !== false ? "checked" : ""} /> Cho ghi giá công khai</label>
          <label class="checkbox-row"><input type="checkbox" name="allow_phone_link" ${g.allow_phone_link !== false ? "checked" : ""} /> Cho để SĐT / Link</label>
          <label class="checkbox-row"><input type="checkbox" name="is_active" ${g.is_active !== false ? "checked" : ""} /> Đang hoạt động</label>
        </div>
        <div class="form-full">
          <label class="field-label">Từ khóa cấm riêng của nhóm (cách nhau bằng dấu phẩy)</label>
          <input class="input" name="banned_keywords" value="${esc(g.banned_keywords || "")}" placeholder="VD: trả góp, link shopee..." />
        </div>
        <div class="form-full">
          <label class="field-label">Ghi chú luật nhóm</label>
          <textarea class="textarea" name="notes" rows="2" placeholder="Nhắc nhanh quy tắc của admin nhóm...">${esc(g.notes || "")}</textarea>
        </div>
      </form>
    `,
    `
      <button class="btn btn-ghost" onclick="closeModal()">Hủy</button>
      <button class="btn btn-primary" onclick="saveGroupModal(${id || "null"})">${id ? "Lưu nhóm" : "Thêm nhóm"}</button>
    `
  );
}

async function saveGroupModal(id) {
  const form = document.getElementById("form-group");
  if (!form.reportValidity()) return;
  const payload = {
    name: form.name.value,
    url: form.url.value,
    category: form.category.value,
    cooldown_hours: Number(form.cooldown_hours.value || 48),
    requires_approval: form.requires_approval.checked,
    allow_price: form.allow_price.checked,
    allow_phone_link: form.allow_phone_link.checked,
    is_active: form.is_active.checked,
    banned_keywords: form.banned_keywords.value,
    notes: form.notes.value,
  };
  try {
    if (id) {
      await api(`/api/groups/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Đã cập nhật hội nhóm.", "ok");
    } else {
      await api("/api/groups", { method: "POST", body: JSON.stringify(payload) });
      showToast("Đã thêm hội nhóm mới.", "ok");
    }
    closeModal();
    await refreshAll();
  } catch (err) {
    showToast(err.message, "warn");
  }
}

function openTemplateModal(id = null) {
  const t = id ? state.templates.find((x) => x.id === id) : {};
  openModal(
    id ? "Chỉnh sửa Mẫu bài viết" : "Tạo Mẫu bài viết mới",
    `
      <form id="form-template" class="form-grid">
        <div>
          <label class="field-label">Tên mẫu *</label>
          <input required class="input" name="name" value="${esc(t.name || "")}" placeholder="VD: Máy văn phòng gọn nhẹ" />
        </div>
        <div>
          <label class="field-label">Phong cách</label>
          <input class="input" name="style" value="${esc(t.style || "")}" placeholder="Gọn gàng, Gaming, Sinh viên..." />
        </div>
        <div class="form-full">
          <label class="field-label">Chèn nhanh biến cấu hình & Spintax</label>
          <div class="chip-list">
            ${TEMPLATE_CHIPS.map((c) => `<span class="chip" onclick="insertTemplateToken('${esc(c)}')">${esc(c)}</span>`).join("")}
          </div>
        </div>
        <div class="form-full">
          <label class="field-label">Nội dung mẫu *</label>
          <textarea required id="tpl-body-input" class="textarea" name="body" rows="8">${esc(t.body || "")}</textarea>
        </div>
        <div class="form-full">
          <label class="checkbox-row"><input type="checkbox" name="is_active" ${t.is_active !== false ? "checked" : ""} /> Bật mẫu này để xoay vòng</label>
        </div>
      </form>
    `,
    `
      <button class="btn btn-ghost" onclick="closeModal()">Hủy</button>
      <button class="btn btn-primary" onclick="saveTemplateModal(${id || "null"})">${id ? "Lưu mẫu" : "Tạo mẫu"}</button>
    `
  );
}

function insertTemplateToken(token) {
  const el = document.getElementById("tpl-body-input");
  if (!el) return;
  const start = el.selectionStart || 0;
  const end = el.selectionEnd || 0;
  el.value = el.value.slice(0, start) + token + el.value.slice(end);
  el.focus();
  el.selectionStart = el.selectionEnd = start + token.length;
}

async function saveTemplateModal(id) {
  const form = document.getElementById("form-template");
  if (!form.reportValidity()) return;
  const payload = {
    name: form.name.value,
    style: form.style.value,
    body: form.body.value,
    is_active: form.is_active.checked,
  };
  try {
    if (id) {
      await api(`/api/templates/${id}`, { method: "PUT", body: JSON.stringify(payload) });
      showToast("Đã lưu mẫu bài viết.", "ok");
    } else {
      await api("/api/templates", { method: "POST", body: JSON.stringify(payload) });
      showToast("Đã tạo mẫu bài viết mới.", "ok");
    }
    closeModal();
    await refreshAll();
  } catch (err) {
    showToast(err.message, "warn");
  }
}

function openSingleScheduleModal() {
  const availLaptops = state.laptops.filter((l) => l.status === "available");
  const activeGroups = state.groups.filter((g) => g.is_active);
  if (availLaptops.length === 0 || activeGroups.length === 0) {
    showToast("Cần ít nhất 1 Laptop 'Đang bán' và 1 Hội nhóm 'Đang hoạt động'.", "warn");
    return;
  }
  openModal(
    "Lên lịch đăng đơn lẻ",
    `
      <form id="form-single-sched" class="form-grid">
        <div class="form-full">
          <label class="field-label">Chọn Laptop</label>
          <select class="select" name="laptop_id">
            ${availLaptops.map((l) => `<option value="${l.id}">${esc(formatLaptopLabel(l))}</option>`).join("")}
          </select>
        </div>
        <div class="form-full">
          <label class="field-label">Chọn Hội nhóm</label>
          <select class="select" name="group_id">
            ${activeGroups.map((g) => `<option value="${g.id}">${esc(g.name)} ${g.cooldown_remaining_hours > 0 ? `(Nghỉ ${g.cooldown_remaining_hours}h)` : ""}</option>`).join("")}
          </select>
        </div>
        <div>
          <label class="field-label">Mẫu nội dung</label>
          <select class="select" name="template_id">
            ${state.templates.map((t) => `<option value="${t.id}">${esc(t.name)}</option>`).join("")}
          </select>
        </div>
        <div>
          <label class="field-label">Thời gian hẹn đăng</label>
          <input required type="datetime-local" class="input" name="scheduled_at" value="${localInputNow(2)}" />
        </div>
      </form>
    `,
    `
      <button class="btn btn-ghost" onclick="closeModal()">Hủy</button>
      <button class="btn btn-primary" onclick="saveSingleScheduleModal()">Thêm vào lịch</button>
    `
  );
}

async function saveSingleScheduleModal() {
  const form = document.getElementById("form-single-sched");
  if (!form.reportValidity()) return;
  try {
    const created = await api("/api/schedule", {
      method: "POST",
      body: JSON.stringify({
        laptop_id: Number(form.laptop_id.value),
        group_id: Number(form.group_id.value),
        template_id: Number(form.template_id.value),
        scheduled_at: form.scheduled_at.value,
      }),
    });
    closeModal();
    state.selectedScheduleId = created.id;
    await refreshAll();
    showToast("Đã thêm lịch đăng mới!", "ok");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

function openSmartScheduleModal() {
  const availLaptops = state.laptops.filter((l) => l.status === "available");
  const activeGroups = state.groups.filter((g) => g.is_active);
  if (availLaptops.length === 0 || activeGroups.length === 0) {
    showToast("Cần ít nhất 1 Laptop 'Đang bán' và 1 Hội nhóm 'Đang hoạt động'.", "warn");
    return;
  }
  const minInterval = Number((state.settings && state.settings.min_interval_minutes) || 12);

  openModal(
    "Tạo lịch thông minh (Tự giãn cách & Xào nội dung)",
    `
      <form id="form-smart-sched" class="form-grid">
        <div class="form-full">
          <label class="field-label">1. Chọn Laptop cần đẩy bài</label>
          <div class="checklist-box">
            ${availLaptops
              .map(
                (l, i) => `
              <label class="checkbox-row">
                <input type="checkbox" name="laptop_ids" value="${l.id}" ${i === 0 ? "checked" : ""} />
                <span>${formatSkuTag(l.sku)} ${esc(l.name)} — <strong>${formatVnd(l.price_vnd)}</strong>${l.image_count ? ` (${l.image_count} ảnh)` : ""}</span>
              </label>
            `
              )
              .join("")}
          </div>
        </div>
        <div class="form-full">
          <label class="field-label">2. Chọn các Hội nhóm mục tiêu</label>
          <div class="checklist-box">
            ${activeGroups
              .map(
                (g) => `
              <label class="checkbox-row">
                <input type="checkbox" name="group_ids" value="${g.id}" ${g.cooldown_remaining_hours <= 0 ? "checked" : ""} />
                <span>${esc(g.name)} ${g.cooldown_remaining_hours > 0 ? `<em style="color:var(--warn-text)">(đang nghỉ ${g.cooldown_remaining_hours}h)</em>` : `<em style="color:var(--ok-text)">(sẵn sàng)</em>`}</span>
              </label>
            `
              )
              .join("")}
          </div>
        </div>
        <div>
          <label class="field-label">Bắt đầu từ lúc</label>
          <input required type="datetime-local" class="input" name="start_at" value="${localInputNow(1)}" />
        </div>
        <div>
          <label class="field-label">Giãn cách giữa mỗi nhóm (phút)</label>
          <input required type="number" min="${Math.max(5, minInterval)}" max="240" class="input" name="interval_minutes" value="${Math.max(15, minInterval)}" />
        </div>
        <div>
          <label class="field-label">Số bài tối đa trong đợt này</label>
          <input required type="number" min="1" max="20" class="input" name="max_posts" value="5" />
        </div>
        <div style="display:flex; flex-direction:column; justify-content:flex-end; gap:6px;">
          <label class="checkbox-row"><input type="checkbox" name="respect_cooldown" checked /> Tự bỏ qua nhóm chưa hết Cooldown</label>
          <label class="checkbox-row"><input type="checkbox" name="respect_daily_limit" checked /> Dừng nếu chạm ngưỡng ngày</label>
        </div>
      </form>
    `,
    `
      <button class="btn btn-ghost" onclick="closeModal()">Hủy</button>
      <button class="btn btn-primary" onclick="runSmartScheduleModal()">Tạo lịch tự động</button>
    `
  );
}

async function runSmartScheduleModal() {
  const form = document.getElementById("form-smart-sched");
  const laptopIds = [...form.querySelectorAll('input[name="laptop_ids"]:checked')].map((el) => Number(el.value));
  const groupIds = [...form.querySelectorAll('input[name="group_ids"]:checked')].map((el) => Number(el.value));
  if (laptopIds.length === 0 || groupIds.length === 0) {
    showToast("Hãy tích chọn ít nhất 1 Laptop và 1 Hội nhóm.", "warn");
    return;
  }
  try {
    const res = await api("/api/schedule/smart-generate", {
      method: "POST",
      body: JSON.stringify({
        laptop_ids: laptopIds,
        group_ids: groupIds,
        start_at: form.start_at.value,
        interval_minutes: Number(form.interval_minutes.value || 15),
        max_posts: Number(form.max_posts.value || 5),
        respect_cooldown: form.respect_cooldown.checked,
        respect_daily_limit: form.respect_daily_limit.checked,
      }),
    });
    closeModal();
    if (res.created && res.created.length > 0) {
      state.selectedScheduleId = res.created[0].id;
    }
    await refreshAll();
    const skippedMsg =
      res.skipped_reasons && res.skipped_reasons.length > 0
        ? ` (${res.skipped_reasons[0]})`
        : "";
    showToast(`Đã tạo ${res.created.length} lịch đăng an toàn${skippedMsg}`, res.created.length ? "ok" : "warn");
  } catch (err) {
    showToast(err.message, "warn");
  }
}

// ---------------------------------------------------------------------------
// Authentication Gate & Session Management
// ---------------------------------------------------------------------------

function renderAuthScreen() {
  const auth = state.auth;
  const screen = document.getElementById("auth-screen");
  const shell = document.getElementById("app-shell");
  if (!screen || !shell) return;

  if (auth.authenticated) {
    screen.style.display = "none";
    shell.style.display = "flex";
    const nameEl = document.getElementById("top-user-name");
    if (nameEl && auth.user) {
      nameEl.textContent = auth.user.display_name || auth.user.username;
    }
    return;
  }

  shell.style.display = "none";
  screen.style.display = "flex";

  if (!auth.has_users) {
    state.authMode = "register";
  } else if (!auth.registration_open) {
    state.authMode = "login";
  }

  const isReg = state.authMode === "register";
  const heading = document.getElementById("auth-heading");
  const hint = document.getElementById("auth-hint");
  const displayWrap = document.getElementById("auth-display-wrap");
  const confirmWrap = document.getElementById("auth-confirm-wrap");
  const submitBtn = document.getElementById("auth-submit-btn");
  const toggleBtn = document.getElementById("auth-toggle-mode");
  const errEl = document.getElementById("auth-error");

  errEl.style.display = "none";
  errEl.textContent = "";

  if (!auth.has_users) {
    heading.textContent = "Thiết lập tài khoản chủ shop lần đầu";
    hint.style.display = "block";
    hint.textContent =
      "Chỉ cần tạo 1 tài khoản cho riêng bạn. Sau khi tạo xong, hệ thống sẽ tự khóa đăng ký công khai để người khác không thể truy cập.";
    submitBtn.textContent = "Tạo tài khoản & Bắt đầu sử dụng";
  } else if (isReg) {
    heading.textContent = "Đăng ký tài khoản mới";
    hint.style.display = "none";
    submitBtn.textContent = "Đăng ký";
  } else {
    heading.textContent = "Đăng nhập";
    hint.style.display = "none";
    submitBtn.textContent = "Đăng nhập";
  }

  displayWrap.style.display = isReg ? "block" : "none";
  confirmWrap.style.display = isReg ? "block" : "none";
  document.getElementById("auth-password").autocomplete = isReg ? "new-password" : "current-password";

  if (auth.has_users && auth.registration_open) {
    toggleBtn.style.display = "inline-flex";
    toggleBtn.textContent = isReg ? "Đã có tài khoản? Quay lại Đăng nhập" : "Tạo tài khoản mới";
  } else {
    toggleBtn.style.display = "none";
  }
}

async function checkAuthAndBoot(fromExpired = false) {
  const status = await api("/api/auth/status?bootstrap=1");
  state.auth = status;
  if (!status.authenticated) {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
    if (!status.has_users) state.authMode = "register";
    else state.authMode = "login";
    renderAuthScreen();
    if (fromExpired) showToast("Vui lòng đăng nhập lại.", "warn");
    return false;
  }

  renderAuthScreen();
  try {
    await refreshAll(false, status.bootstrap || null);
  } catch (err) {
    showToast((err && err.message) || "Không tải được dữ liệu từ máy chủ.", "warn");
  }
  if (!state.pollTimer) {
    state.pollTimer = setInterval(() => {
      if (state.auth && state.auth.authenticated && !document.hidden) {
        refreshAll(true).catch(() => {});
      }
    }, 45000);
  }
  return true;
}

async function handleAuthSubmit(e) {
  e.preventDefault();
  const username = document.getElementById("auth-username").value.trim();
  const password = document.getElementById("auth-password").value;
  const displayName = document.getElementById("auth-display-name").value.trim();
  const confirm = document.getElementById("auth-confirm").value;
  const errEl = document.getElementById("auth-error");

  errEl.style.display = "none";
  if (state.authMode === "register" && password !== confirm) {
    errEl.textContent = "Mật khẩu xác nhận không khớp.";
    errEl.style.display = "block";
    return;
  }

  const endpoint = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
  const body =
    state.authMode === "register"
      ? { username, password, display_name: displayName }
      : { username, password };

  try {
    await api(endpoint, { method: "POST", body: JSON.stringify(body) });
    document.getElementById("auth-password").value = "";
    document.getElementById("auth-confirm").value = "";
    await checkAuthAndBoot(false);
    showToast(state.authMode === "register" ? "Tạo tài khoản thành công!" : "Đăng nhập thành công!", "ok");
  } catch (err) {
    errEl.textContent = err.message;
    errEl.style.display = "block";
  }
}

async function handleLogout() {
  try {
    await api("/api/auth/logout", { method: "POST" });
  } catch {
    // ignore
  }
  await checkAuthAndBoot(false);
}

// ---------------------------------------------------------------------------
// Event Wiring & Startup
// ---------------------------------------------------------------------------

document.addEventListener("DOMContentLoaded", async () => {
  document.getElementById("auth-form").addEventListener("submit", handleAuthSubmit);
  document.getElementById("auth-toggle-mode").addEventListener("click", () => {
    state.authMode = state.authMode === "login" ? "register" : "login";
    renderAuthScreen();
  });
  document.getElementById("btn-logout").addEventListener("click", handleLogout);

  document.querySelectorAll(".rail-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchView(btn.dataset.view));
  });

  document.getElementById("btn-top-add-laptop").addEventListener("click", () => openLaptopModal());
  document.getElementById("btn-add-laptop").addEventListener("click", () => openLaptopModal());
  document.getElementById("btn-top-smart-schedule").addEventListener("click", () => openSmartScheduleModal());
  document.getElementById("btn-open-smart-schedule").addEventListener("click", () => openSmartScheduleModal());
  document.getElementById("btn-add-single-schedule").addEventListener("click", () => openSingleScheduleModal());
  document.getElementById("btn-add-group").addEventListener("click", () => openGroupModal());
  document.getElementById("btn-add-template").addEventListener("click", () => openTemplateModal());
  document.getElementById("btn-test-spin").addEventListener("click", runTemplateTestSpin);

  document.getElementById("modal-close").addEventListener("click", closeModal);
  document.getElementById("modal-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "modal-backdrop") closeModal();
  });

  document.querySelectorAll("#laptop-filter-tabs .tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#laptop-filter-tabs .tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.laptopFilter = btn.dataset.status;
      renderLaptops();
    });
  });

  document.getElementById("laptop-search").addEventListener("input", (e) => {
    state.laptopSearch = e.target.value;
    renderLaptops();
  });

  document.querySelectorAll("#schedule-filter-tabs .tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll("#schedule-filter-tabs .tab-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      state.scheduleFilter = btn.dataset.status;
      renderSchedule();
    });
  });

  document.getElementById("settings-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const allowRegEl = document.getElementById("set-allow-registration");
      await api("/api/settings", {
        method: "PUT",
        body: JSON.stringify({
          values: {
            daily_post_limit: document.getElementById("set-daily-limit").value,
            min_interval_minutes: document.getElementById("set-min-interval").value,
            default_cooldown_hours: document.getElementById("set-default-cooldown").value,
            global_sensitive_words: document.getElementById("set-sensitive-words").value,
            windows_toast_enabled: document.getElementById("set-toast-enabled").checked ? "1" : "0",
            sound_alert_enabled: document.getElementById("set-sound-enabled").checked ? "1" : "0",
            telegram_enabled: document.getElementById("set-telegram-enabled").checked ? "1" : "0",
            telegram_bot_token: document.getElementById("set-telegram-token").value.trim(),
            telegram_chat_id: document.getElementById("set-telegram-chat-id").value.trim(),
            allow_registration: allowRegEl && allowRegEl.checked ? "1" : "0",
          },
        }),
      });
      await refreshAll();
      showToast("Đã lưu cài đặt an toàn & thông báo!", "ok");
    } catch (err) {
      showToast(err.message, "warn");
    }
  });

  document.getElementById("password-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api("/api/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: document.getElementById("pw-current").value,
          new_password: document.getElementById("pw-new").value,
        }),
      });
      document.getElementById("pw-current").value = "";
      document.getElementById("pw-new").value = "";
      showToast("Đã đổi mật khẩu thành công!", "ok");
    } catch (err) {
      showToast(err.message, "warn");
    }
  });

  document.getElementById("btn-test-toast").addEventListener("click", async () => {
    const res = await api("/api/settings/test-toast", { method: "POST" });
    showToast(res.ok ? "Đã gửi thông báo Windows thử nghiệm!" : "Không gửi được Windows Toast.", res.ok ? "ok" : "warn");
  });

  document.getElementById("btn-test-telegram").addEventListener("click", async () => {
    const res = await api("/api/settings/test-telegram", { method: "POST" });
    showToast(res.message, res.ok ? "ok" : "warn");
  });

  document.getElementById("btn-req-browser-notif").addEventListener("click", async () => {
    if (!("Notification" in window)) {
      showToast("Trình duyệt không hỗ trợ Notification API.", "warn");
      return;
    }
    const perm = await Notification.requestPermission();
    showToast(perm === "granted" ? "Đã bật thông báo trên trình duyệt!" : `Trạng thái quyền: ${perm}`, perm === "granted" ? "ok" : "warn");
  });

  await checkAuthAndBoot(false);
});
