import unittest
from transcript import format_transcript as fmt
import preferences


class TestTranscript(unittest.TestCase):
    def test_bilingual(self):
        self.assertEqual(fmt('嗯，另外继续嗯测试一下，然后嗯看能不能把这个传GitHub。'),
                         '另外继续测试一下，然后看能不能把这个传GitHub。')
        self.assertEqual(fmt('呃嗯，那个，就是，我我希望试一下test test。'),
                         '我希望试一下test test。')

    def test_actual_sample(self):
        self.assertEqual(fmt('嗯，今天有三件事：第一，检查文档；第二，确认时间；第三，发送邮件。'),
                         '今天有三件事：\n1. 检查文档\n2. 确认时间\n3. 发送邮件')

    def test_styles(self):
        s = '嗯，第一，启动。第二，检查。'
        self.assertEqual(fmt(s, 'structured'), '1. 启动\n2. 检查')
        self.assertEqual(fmt(s, 'clean'), '第一，启动。第二，检查。')
        self.assertEqual(fmt(s, 'verbatim'), s)
        self.assertEqual(preferences.validate({'key':'cmd+t'})['style'], 'structured')
        with self.assertRaises(ValueError):
            preferences.validate({'style':'unknown'})

    def test_lists(self):
        self.assertEqual(fmt('一是准备文档，二是开会。'), '1. 准备文档\n2. 开会')
        self.assertEqual(fmt('第一点是安全，第二点是效率。'), '1. 安全\n2. 效率')
        self.assertEqual(fmt('首先，运行测试，其次，编译，最后，发布。'),
                         '1. 运行测试\n2. 编译\n3. 发布')
        self.assertEqual(fmt('Two tasks. First, review the PR. Second, run tests.'),
                         'Two tasks:\n1. review the PR\n2. run tests')
        self.assertEqual(fmt('第一，是否要重试？第二，费用是多少？'),
                         '1. 是否要重试？\n2. 费用是多少？')

    def test_preserve(self):
        for s in ('嗯。', '嗯嗯', '嗯哼，我听到了。', '那个人就是我说的那个同事。', '呃逆是怎么回事？',
                  '测试，测试，test，test。','测试测试 testtest', '不要不要，真的真的不要。',
                  '第一天开会，第二天休息。','我拿了第一，他拿了第二。','First place and second place',
                  'I like this, you know the price.', 'It is 10 um, not 20 um.', 'We met at UM.',
                  '系统版本是1.1.0，费用是12.50元，时间是10:30。','第一，更新。第三，发布。',
                  '“嗯，第一，打开，第二，关闭”', '我说的“呃”字。','Keep "um" and `uh`.',
                  'https://example.com/um', 'um@example.org','第一眼就认出来了。', 'OpenAI API and HTTP.',
                  '12. abc\n13. xyz', 'Order 2.3 units on 2025-05-05.'):
            with self.subTest(s=s):
                self.assertEqual(fmt(s), s)

    def test_english(self):
        self.assertEqual(fmt('Um, I, I think we, uh, need more time.'), 'I think we need more time.')
        self.assertEqual(fmt('Uh, we need to, um, test.'), 'We need to test.')

    def test_paragraphs(self):
        self.assertEqual(fmt('先说结论。另起一段，我们再看细节。'), '先说结论。\n\n我们再看细节。')
        self.assertEqual(fmt('Please review. New paragraph. Thank you.'), 'Please review.\n\nThank you.')

    def test_stable(self):
        for s in ('嗯，第一，下载，第二，安装。','Um, we, uh, agree.', '嗯，我希望检查一下这个。'):
            self.assertEqual(fmt(fmt(s)), fmt(s))


if __name__ == '__main__':
    unittest.main()
