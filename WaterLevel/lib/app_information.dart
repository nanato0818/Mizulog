import 'dart:convert';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

const mizulogSite = 'https://d2zawdpnxdsds2.cloudfront.net';
const mizulogContact = 'pxiaxiang@gmail.com';
const informationChannel = MethodChannel('water/information');

Future<void> openMizulogLink(BuildContext context, String url) async {
  try {
    await informationChannel.invokeMethod<void>('openURL', url);
  } catch (_) {
    if (context.mounted) {
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(const SnackBar(content: Text('開けませんでした。連絡先をコピーできます。')));
    }
  }
}

class MizulogInformationPage extends StatelessWidget {
  const MizulogInformationPage({super.key, required this.page});
  final String page;
  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF5FAFA),
    appBar: AppBar(
      title: Text(
        {'help': '使い方', 'privacy': 'プライバシーポリシー', 'support': 'お問い合わせ'}[page] ??
            'アプリ情報',
      ),
      backgroundColor: const Color(0xFFF5FAFA),
    ),
    body: FutureBuilder<String>(
      future: rootBundle.loadString('assets/legal/mizulog-pages.json'),
      builder: (context, snapshot) {
        if (snapshot.hasError) {
          return const Center(child: Text('読み込めませんでした。'));
        }
        if (!snapshot.hasData) {
          return const Center(child: CircularProgressIndicator());
        }
        final document = (jsonDecode(snapshot.data!) as Map)[page] as Map;
        return ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 32),
          children: [
            for (final section in document['sections'] as List)
              Padding(
                padding: const EdgeInsets.only(bottom: 22),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      section['title'] as String,
                      style: const TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                    const SizedBox(height: 8),
                    SelectableText(
                      section['body'] as String,
                      style: const TextStyle(
                        fontSize: 14,
                        height: 1.7,
                        color: Color(0xFF526D73),
                      ),
                    ),
                  ],
                ),
              ),
            if (page == 'support') ...[
              FilledButton.tonal(
                onPressed: () => openMizulogLink(
                  context,
                  'mailto:$mizulogContact?subject=Mizulog',
                ),
                child: const Text('メールで問い合わせる'),
              ),
              TextButton(
                onPressed: () async {
                  await Clipboard.setData(
                    const ClipboardData(text: mizulogContact),
                  );
                  if (context.mounted) {
                    ScaffoldMessenger.of(
                      context,
                    ).showSnackBar(const SnackBar(content: Text('コピーしました')));
                  }
                },
                child: const Text('メールアドレスをコピー'),
              ),
            ],
            TextButton(
              onPressed: () =>
                  openMizulogLink(context, '$mizulogSite/$page.html'),
              child: const Text('Webで開く'),
            ),
          ],
        );
      },
    ),
  );
}

class MizulogAboutPage extends StatefulWidget {
  const MizulogAboutPage({super.key});
  @override
  State<MizulogAboutPage> createState() => _MizulogAboutPageState();
}

class _MizulogAboutPageState extends State<MizulogAboutPage> {
  String version = '—', reference = '—';
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final info = await informationChannel.invokeMapMethod<String, dynamic>(
        'version',
      );
      if (mounted) {
        setState(() => version = '${info?['version']} (${info?['build']})');
      }
      // Read a previously created identity only. Do not create tracking IDs just to view this page.
      final identity = await informationChannel.invokeMethod<String>(
        'notificationReference',
      );
      if (mounted) setState(() => reference = identity ?? '未登録');
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    backgroundColor: const Color(0xFFF5FAFA),
    appBar: AppBar(
      title: const Text('アプリ情報'),
      backgroundColor: const Color(0xFFF5FAFA),
    ),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        const Text(
          'Mizulog',
          style: TextStyle(fontSize: 28, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 6),
        Text(version, style: const TextStyle(color: Color(0xFF71878B))),
        const SizedBox(height: 24),
        for (final entry in [
          ('help', '使い方'),
          ('support', 'お問い合わせ'),
          ('privacy', 'プライバシーポリシー'),
        ])
          ListTile(
            title: Text(entry.$2),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => MizulogInformationPage(page: entry.$1),
              ),
            ),
          ),
        const SizedBox(height: 24),
        const Text(
          '通知設定の照会ID',
          style: TextStyle(fontSize: 12, color: Color(0xFF71878B)),
        ),
        const SizedBox(height: 8),
        SelectableText(reference, style: const TextStyle(fontSize: 12)),
      ],
    ),
  );
}
